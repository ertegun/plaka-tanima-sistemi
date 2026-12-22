"""Uygulama giriş noktası.

Çalıştırma:  python -m app            (config.yaml'ı okur)
            PB_CONFIG=... python -m app
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import select

from . import __version__
from .api import auth, events, gate_settings, gates, maintenance, parkings, registry, system
from .core.config import DecisionCfg, GateCfg, ParkingCfg, Settings, SiteCfg, load_settings
from .core.security import hash_password
from .db.models import User
from .db.session import init_engine, session_scope
from .services.bus import bus
from .services.gate_admin import GateManager
from .services.processor import Processor
from .services.retention import purge_images, purge_records
from .tools.backup import has_backup_today, make_backup
from .vision.alpr import Recognizer, make_recognizer

log = logging.getLogger("app")
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def setup_logging(settings: Settings) -> None:
    logs = settings.data_dir / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    root = logging.getLogger()
    if any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        return
    root.setLevel(logging.INFO)
    fh = RotatingFileHandler(logs / "app.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(fh)
    root.addHandler(sh)


def apply_runtime_overrides(settings: Settings) -> None:
    path = settings.data_dir / "runtime.json"
    if path.exists():
        data = json.loads(path.read_text("utf-8"))
        if "decision" in data:
            settings.decision = DecisionCfg(**data["decision"])
        if "site" in data:
            settings.site = SiteCfg(**data["site"])
        if "parkings" in data:
            settings.parkings = [ParkingCfg(**p) for p in data["parkings"]]
        if "gates" in data:   # arayüzden düzenlenen kapılar config.yaml'ı ezer (M6.7)
            try:
                settings.gates = [GateCfg(**g) for g in data["gates"]]
            except Exception:
                log.exception("runtime.json içindeki kapılar geçersiz, config.yaml kullanılıyor")


def ensure_admin(settings: Settings) -> None:
    with session_scope() as s:
        if s.exec(select(User)).first():
            return
        pw = secrets.token_urlsafe(9)
        s.add(User(username="admin", password_hash=hash_password(pw), role="admin"))
        s.commit()
    note = settings.data_dir / "ILK_ADMIN_PAROLASI.txt"
    note.write_text(f"kullanici: admin\nparola: {pw}\nGiris yaptiktan sonra bu dosyayi silin.\n",
                    encoding="utf-8")
    log.warning("İlk admin oluşturuldu → kullanıcı: admin  parola: %s  (%s)", pw, note)


async def _housekeeping(settings: Settings, proc: Processor) -> None:
    n = 0
    while True:
        try:
            if n % 60 == 0 and not await asyncio.to_thread(has_backup_today, settings):   # günde bir DB yedeği
                await asyncio.to_thread(make_backup, settings, "gunluk")
            if n % 360 == 0:                      # ~6 saatte bir
                await asyncio.to_thread(purge_records, settings)   # önce kayıtlar: süresi biten etiketlilerin görüntüleri de gider
                await asyncio.to_thread(purge_images, settings)
            for gs in proc.gates.values():        # röle sağlık kontrolü (M4.5)
                await asyncio.to_thread(gs.relay.status)
            n += 1
        except Exception:
            log.exception("Bakım görevi hatası")
        await asyncio.sleep(60)


def create_app(settings: Settings | None = None, recognizer: Recognizer | None = None,
               start_workers: bool = True) -> FastAPI:
    settings = settings or load_settings()
    setup_logging(settings)
    apply_runtime_overrides(settings)
    init_engine(":memory:" if str(settings.db_path).endswith(":memory:") else settings.db_path,
                before_migrate=lambda: make_backup(settings, "migration"))
    ensure_admin(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        bus.bind_loop(asyncio.get_running_loop())
        app.state.recognizer = recognizer if recognizer is not None else \
            await asyncio.to_thread(make_recognizer, settings.alpr, settings.data_dir / "models")
        if start_workers:
            from .vision.pipeline import GateWorker
            for g in settings.gates:
                if g.enabled and (g.camera.sub_url or g.camera.main_url):
                    w = GateWorker(g, app.state.recognizer, app.state.processor)
                    w.start()
                    app.state.workers[g.id] = w
        task = asyncio.create_task(_housekeeping(settings, app.state.processor))
        log.info("Hazır: http://%s:%s  (%d kapı, ALPR: %s)", settings.http.host, settings.http.port,
                 len(settings.gates), app.state.recognizer.name)
        yield
        task.cancel()
        for w in app.state.workers.values():
            w.stop()

    app = FastAPI(title="Plaka Bariyer", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.version = __version__
    app.state.processor = Processor(settings)
    app.state.workers = {}
    app.state.start_workers = start_workers
    app.state.recognizer = recognizer or Recognizer()
    app.state.gate_manager = GateManager(app)

    for r in (auth.router, registry.router, events.router, gates.router, gate_settings.router,
              system.router, maintenance.router, parkings.router):
        app.include_router(r)

    if (FRONTEND / "index.html").exists():
        # React arayüzü (npm run build çıktısı). API yolları önce eşleşir.
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="ui")

        @app.middleware("http")
        async def no_cache_index(request, call_next):
            # Güncellemeden sonra tarayıcı eski index.html'i (eski arayüzü) göstermesin
            resp = await call_next(request)
            if request.url.path in ("/", "/index.html"):
                resp.headers["Cache-Control"] = "no-cache"
            return resp
    else:
        @app.get("/", include_in_schema=False)
        def no_ui():
            return HTMLResponse(
                "<h3>Arayüz derlenmemiş</h3><p><code>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</code> "
                "komutunu çalıştırıp servisi yeniden başlatın. API: <a href='/docs'>/docs</a></p>")

    return app
