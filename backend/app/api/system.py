"""Sistem durumu, karar ayarları, simülasyon ve WebSocket."""
from __future__ import annotations

import asyncio
import os
import time

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, WebSocket
from pydantic import BaseModel

from ..core.config import DecisionCfg, SiteCfg, VideoCfg
from ..core.security import read_token
from ..db.models import AuditLog, User
from ..db.session import session_scope
from ..services.bus import bus
from ..services.gate_admin import write_runtime
from ..vision.alpr import crop
from ..vision.types import PlateRead
from ..vision.voting import vote
from .deps import COOKIE, actor, current_user, require_admin

router = APIRouter(prefix="/api", tags=["system"])
_START = time.time()


@router.get("/status")
def status(request: Request, _: User = Depends(current_user)):
    st = request.app.state
    info: dict = {"uptime_s": int(time.time() - _START), "version": st.version,
                  "alpr": st.recognizer.name, "alpr_available": st.recognizer.available,
                  "dev_mode": st.settings.dev_mode, "retention_days": st.settings.retention_days}
    try:
        import psutil
        p = psutil.Process(os.getpid())
        info["rss_mb"] = round(p.memory_info().rss / 1e6, 1)
        info["cpu_percent"] = psutil.cpu_percent(interval=None)
    except ImportError:
        pass
    return info


@router.get("/settings/decision")
def get_decision(request: Request, _: User = Depends(current_user)):
    return request.app.state.settings.decision


@router.put("/settings/decision")
def put_decision(body: DecisionCfg, request: Request, user: User = Depends(require_admin)):
    if not (0 < body.t_low < body.t_high <= 1):
        raise HTTPException(400, "0 < t_low < t_high ≤ 1 olmalı")
    st = request.app.state
    st.settings.decision = body
    # Kalıcı: config.yaml'ı ellemeden data/runtime.json'a yaz
    write_runtime(st.settings, "decision", body.model_dump())
    with session_scope() as s:
        s.add(AuditLog(user=actor(user), action="decision_update", detail=body.model_dump()))
        s.commit()
    return body


@router.get("/settings/video")
def get_video(request: Request, _: User = Depends(current_user)):
    return request.app.state.settings.video


@router.put("/settings/video")
def put_video(body: VideoCfg, request: Request, user: User = Depends(require_admin)):
    """Geçiş videosu (M1.10). Çalışan kapı hatları aynı nesneyi okur: yerinde güncellenir, hemen geçerli."""
    if not (160 <= body.width <= 1280 and 1 <= body.fps <= 15 and 0 <= body.pre_s <= 10
            and 0 <= body.post_s <= 10 and 10 <= body.max_s <= 600):
        raise HTTPException(400, "Genişlik 160–1280, fps 1–15, ön/son kayıt 0–10 sn, en uzun 10–600 sn olmalı")
    st = request.app.state
    for k, v in body.model_dump().items():
        setattr(st.settings.video, k, v)
    write_runtime(st.settings, "video", body.model_dump())
    with session_scope() as s:
        s.add(AuditLog(user=actor(user), action="video_update", detail=body.model_dump()))
        s.commit()
    return st.settings.video


@router.get("/settings/kvkk")
def get_kvkk(request: Request, _: User = Depends(current_user)):
    """Aydınlatma metni için veri sorumlusu bilgisi ve geçerli saklama süreleri (gün)."""
    st = request.app.state.settings
    return {"site": st.site, "retention_days": st.retention_days,
            "event_retention_days": st.event_retention_days,
            "label_retention_days": st.label_retention_days}


@router.put("/settings/site")
def put_site(body: SiteCfg, request: Request, user: User = Depends(require_admin)):
    body = SiteCfg(**{k: v.strip() for k, v in body.model_dump().items()})
    st = request.app.state
    st.settings.site = body
    write_runtime(st.settings, "site", body.model_dump())
    with session_scope() as s:
        s.add(AuditLog(user=actor(user), action="site_update", detail=body.model_dump()))
        s.commit()
    return body


# ---------------- Simülasyon / test (dev_mode) ----------------
class SimRead(BaseModel):
    text: str
    conf: float = 0.9


class SimIn(BaseModel):
    gate_id: str
    reads: list[SimRead]
    direction: str | None = None      # entry | exit (boşsa kapı ayarı)


def _dev(request: Request) -> None:
    if not request.app.state.settings.dev_mode:
        raise HTTPException(403, "Simülasyon kapalı (dev_mode: false)")


@router.post("/dev/simulate")
def simulate(body: SimIn, request: Request, user: User = Depends(require_admin)):
    """Kamera olmadan bir geçişi simüle eder: okumalar oylanır ve gerçek karar akışından geçer."""
    _dev(request)
    proc = request.app.state.processor
    if body.gate_id not in proc.gates:
        raise HTTPException(404, "Kapı yok")
    reads = [PlateRead(text=r.text, char_confs=[r.conf] * len(r.text), frame_idx=i)
             for i, r in enumerate(body.reads)]
    v = vote(reads)
    if v is None:
        raise HTTPException(400, "Geçerli okuma yok")
    ev = proc.process(body.gate_id, v, reads, direction=body.direction)
    return ev


@router.post("/dev/recognize")
async def recognize(request: Request, gate_id: str = Form(...), process: bool = Form(False),
                    file: UploadFile = File(...), user: User = Depends(require_admin)):
    """Bir fotoğraf yükleyip ALPR'ı dener; process=true ise karar akışına da sokar."""
    _dev(request)
    import cv2

    st = request.app.state
    data = np.frombuffer(await file.read(), np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Görüntü okunamadı")
    if not st.recognizer.available:
        raise HTTPException(503, "ALPR modeli yüklü değil")
    t0 = time.perf_counter()
    reads = await asyncio.to_thread(st.recognizer.recognize, img)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    out = {"ms": ms, "reads": [{"text": r.text, "confs": r.char_confs, "box": r.box,
                                "det_conf": r.det_conf} for r in reads]}
    if process and reads:
        if gate_id not in st.processor.gates:
            raise HTTPException(404, "Kapı yok")
        v = vote(reads[:1])
        ev = await asyncio.to_thread(st.processor.process, gate_id, v, reads[:1], img,
                                     crop(img, reads[0].box))
        out["event"] = ev
    return out


# ---------------- WebSocket ----------------
@router.websocket("/ws")
async def ws(websocket: WebSocket):
    token = websocket.cookies.get(COOKIE) or websocket.query_params.get("token")
    if not token or read_token(token, websocket.app.state.settings.secret_key) is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    q = bus.subscribe()
    try:
        while True:
            try:
                msg = await asyncio.wait_for(q.get(), timeout=25)
                await websocket.send_text(msg)
            except TimeoutError:
                await websocket.send_text('{"type":"ping"}')
    except Exception:  # noqa: BLE001, S110  (istemci koptu)
        pass
    finally:
        bus.unsubscribe(q)
