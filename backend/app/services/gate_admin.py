"""Kapı yapılandırmasını çalışırken değiştirme (M6.7).

Arayüzden yapılan kapı/kamera/röle/ROI değişiklikleri data/runtime.json'a yazılır ve
config.yaml'daki `gates` listesini ezer. Değişen kapının görüntü hattı ve röle istemcisi
servis yeniden başlatılmadan yeniden kurulur.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path

from ..core.config import GateCfg, Settings
from ..relay.client import make_relay
from .processor import GateState

log = logging.getLogger(__name__)
_lock = threading.Lock()
GATE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def runtime_path(settings: Settings) -> Path:
    return settings.data_dir / "runtime.json"


def read_runtime(settings: Settings) -> dict:
    p = runtime_path(settings)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        log.exception("runtime.json okunamadı")
        return {}


def write_runtime(settings: Settings, key: str, value) -> None:
    with _lock:
        data = read_runtime(settings)
        data[key] = value
        p = runtime_path(settings)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
        tmp.replace(p)


def validate_gate(cfg: GateCfg) -> None:
    """Hatalıysa ValueError fırlatır (mesaj kullanıcıya gösterilir)."""
    if not GATE_ID_RE.match(cfg.id):
        raise ValueError("Kapı kimliği küçük harf, rakam, - veya _ olmalı (en fazla 32 karakter)")
    if not cfg.name.strip():
        raise ValueError("Kapı adı boş olamaz")
    if cfg.direction not in ("entry", "exit", "both"):
        raise ValueError("Yön entry / exit / both olmalı")
    pts = cfg.camera.roi
    if not 3 <= len(pts) <= 32:
        raise ValueError("ROI 3–32 köşeli bir çokgen olmalı")
    if not all(0 <= x <= 1 and 0 <= y <= 1 for x, y in pts):
        raise ValueError("ROI köşeleri 0–1 aralığında olmalı")
    area = abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2
    if area < 0.01:
        raise ValueError("ROI çok küçük")
    if not (100 <= cfg.relay.pulse_ms <= 3000):
        raise ValueError("Röle darbe süresi 100–3000 ms olmalı")
    if not (0.0005 <= cfg.camera.motion_threshold <= 0.5):
        raise ValueError("Hareket eşiği 0.0005–0.5 arasında olmalı")
    if not (1 <= cfg.camera.min_reads <= cfg.camera.burst_frames <= 60):
        raise ValueError("1 ≤ min. okuma ≤ kare sayısı ≤ 60 olmalı")
    url = cfg.relay.url.strip().lower()
    if url.startswith("usb-hid"):
        if not re.fullmatch(r"usb-hid(:[1-8])?", url):
            raise ValueError("USB röle adresi 'usb-hid' veya 'usb-hid:<kanal 1–8>' olmalı")
    elif url.startswith("rs232"):
        if not re.fullmatch(r"rs232:(com\d+|/dev/[\w/.-]+):[1-3]", url):
            raise ValueError("RS232 röle adresi 'rs232:<port>:<kanal 1–3>' olmalı (ör. rs232:COM3:1)")
    elif url and url != "mock" and not url.startswith(("http://", "https://")):
        raise ValueError("Röle adresi http://, 'usb-hid[:kanal]', 'rs232:<port>:<kanal>' veya 'mock' olmalı")


class GateManager:
    """Kapıları processor + görüntü hattı (worker) üzerinde canlı olarak günceller."""

    def __init__(self, app) -> None:
        self.app = app

    @property
    def settings(self) -> Settings:
        return self.app.state.settings

    def persist(self) -> None:
        write_runtime(self.settings, "gates",
                      [g.model_dump(mode="json") for g in self.settings.gates])

    def upsert(self, cfg: GateCfg, *, start_worker: bool = True) -> GateCfg:
        validate_gate(cfg)
        st = self.app.state
        gates = self.settings.gates
        idx = next((i for i, g in enumerate(gates) if g.id == cfg.id), None)
        if idx is None:
            gates.append(cfg)
        else:
            gates[idx] = cfg
        # İşleyici durumu: bekleme süresi (R6) bilgisini koru
        old = st.processor.gates.get(cfg.id)
        gs = GateState(cfg=cfg, relay=make_relay(cfg.relay))
        if old is not None:
            gs.last_open_ts, gs.last_open_ref = old.last_open_ts, old.last_open_ref
            gs.last_event_id = old.last_event_id
            gs.lock = old.lock
        st.processor.gates[cfg.id] = gs
        self._restart_worker(cfg, start_worker)
        self.persist()
        log.info("Kapı güncellendi: %s", cfg.id)
        return cfg

    def delete(self, gate_id: str) -> None:
        st = self.app.state
        self.settings.gates[:] = [g for g in self.settings.gates if g.id != gate_id]
        st.processor.gates.pop(gate_id, None)
        w = st.workers.pop(gate_id, None)
        if w:
            w.stop()
        self.persist()
        log.info("Kapı silindi: %s", gate_id)

    def _restart_worker(self, cfg: GateCfg, start: bool) -> None:
        st = self.app.state
        w = st.workers.pop(cfg.id, None)
        if w:
            w.stop()
        if not (start and getattr(st, "start_workers", True)):
            return
        if cfg.enabled and (cfg.camera.sub_url or cfg.camera.main_url):
            from ..vision.pipeline import GateWorker
            nw = GateWorker(cfg, st.recognizer, st.processor)
            nw.start()
            st.workers[cfg.id] = nw


def probe_camera(url: str, timeout_s: float = 8.0) -> dict:
    """Kamerayı açıp tek kare almayı dener. Başarılıysa çözünürlük ve JPEG döner."""
    import cv2

    result: dict = {"ok": False}

    def work() -> None:
        src: str | int = int(url) if url.isdigit() else url
        cap = cv2.VideoCapture(src, cv2.CAP_FFMPEG) if isinstance(src, str) else cv2.VideoCapture(src)
        try:
            if not cap.isOpened():
                result["error"] = "Akış açılamadı (adres, kullanıcı/parola veya ağ)"
                return
            for i in range(15):
                ok, frame = cap.read()
                # USB kameranın ilk kareleri pozlama ayarlanana kadar siyah gelir
                if ok and frame is not None and (isinstance(src, str) or i >= 8):
                    h, w = frame.shape[:2]
                    small = cv2.resize(frame, (960, int(h * 960 / w))) if w > 960 else frame
                    ok2, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 75])
                    result.update(ok=True, width=w, height=h,
                                  jpeg=buf.tobytes() if ok2 else None)
                    return
            result["error"] = "Bağlandı ama kare okunamadı"
        finally:
            cap.release()

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(timeout_s)
    if t.is_alive():
        return {"ok": False, "error": f"{timeout_s:.0f} sn içinde yanıt yok"}
    return result
