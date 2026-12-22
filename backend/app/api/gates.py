"""Kapılar: durum, manuel açma, canlı kare (M6.2, M6.4, M4.5)."""
from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ..db.models import User
from .deps import actor, current_user

router = APIRouter(prefix="/api/gates", tags=["gates"])


@router.get("")
def list_gates(request: Request, _: User = Depends(current_user)):
    proc = request.app.state.processor
    workers = request.app.state.workers
    out = []
    for gid, gs in proc.gates.items():
        w = workers.get(gid)
        out.append({
            "id": gid, "name": gs.cfg.name, "direction": gs.cfg.direction,
            "door": gs.cfg.door.strip() or gs.cfg.name, "parking": gs.cfg.parking,
            "open_on_exit": gs.cfg.open_on_exit, "enabled": gs.cfg.enabled,
            "camera_online": w.online if w else False,
            "camera_configured": bool(gs.cfg.camera.sub_url or gs.cfg.camera.main_url),
            "relay_url": gs.cfg.relay.url, "relay_online": gs.relay.online,
            "relay_status": gs.relay.last_status, "last_event_id": gs.last_event_id,
            "stats": w.stats if w else None, "motion": round(w.motion.last_ratio, 4) if w else None,
        })
    return out


class OpenIn(BaseModel):
    reason: str = ""


@router.post("/{gate_id}/open")
def manual_open(gate_id: str, body: OpenIn, request: Request, user: User = Depends(current_user)):
    proc = request.app.state.processor
    if gate_id not in proc.gates:
        raise HTTPException(404, "Kapı yok")
    w = request.app.state.workers.get(gate_id)
    frame = w.snapshot() if w else None     # tıklama anındaki kamera karesi (kayıt için)
    return proc.manual_open(gate_id, actor(user), body.reason.strip(), frame)


@router.post("/{gate_id}/relay/check")
def relay_check(gate_id: str, request: Request, _: User = Depends(current_user)):
    proc = request.app.state.processor
    if gate_id not in proc.gates:
        raise HTTPException(404)
    gs = proc.gates[gate_id]
    return {"online": gs.relay.online, "status": gs.relay.status()}


def _jpeg(w, frame, roi: bool) -> bytes | None:
    """Kareyi 960 px genişliğe indirir, istenirse ROI çokgenini çizer, JPEG'e çevirir."""
    import cv2

    h, wd = frame.shape[:2]
    if wd > 960:
        frame = cv2.resize(frame, (960, int(h * 960 / wd)))
    if roi:   # ROI çerçevesini çiz (ayarlar ekranı kendi çerçevesini çizer: ?roi=false)
        from ..vision.motion import roi_px
        frame = frame.copy()
        pts = roi_px(frame.shape, w.cfg.camera.roi)
        fill = frame.copy()
        cv2.fillPoly(fill, [pts], (94, 197, 34))   # BGR: yeşil, saydam iç
        frame = cv2.addWeighted(fill, 0.2, frame, 0.8, 0)
        cv2.polylines(frame, [pts], True, (94, 197, 34), 2)
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return buf.tobytes() if ok else None


@router.get("/{gate_id}/snapshot.jpg")
def snapshot(gate_id: str, request: Request, roi: bool = True, _: User = Depends(current_user)):
    w = request.app.state.workers.get(gate_id)
    frame = w.snapshot() if w else None
    if frame is None:
        raise HTTPException(503, "Kamera görüntüsü yok")
    data = _jpeg(w, frame, roi)
    if data is None:
        raise HTTPException(500, "Görüntü kodlanamadı")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


LIVE_FPS = 12
LIVE_IDLE_S = 5.0     # bu kadar yeni kare gelmezse akış kapanır, tarayıcı yeniden bağlanır


@router.get("/{gate_id}/live.mjpg")
async def live(gate_id: str, request: Request, roi: bool = True, _: User = Depends(current_user)):
    """Canlı görüntü (MJPEG): tarayıcı <img> ile kesintisiz oynatır. Kamera akışından ayrı
    bağlantı açmaz; görüntü hattının zaten okuduğu son kareyi gönderir."""
    if gate_id not in request.app.state.workers:
        raise HTTPException(503, "Kamera görüntüsü yok")

    async def frames():
        last_seq, last_new = -1, time.monotonic()
        while not await request.is_disconnected():
            w = request.app.state.workers.get(gate_id)   # kapı ayarı değişince hat yeniden kurulur
            frame, _, seq = w.main.latest() if w else (None, 0.0, -1)
            if frame is not None and seq != last_seq:
                last_seq, last_new = seq, time.monotonic()
                data = await asyncio.to_thread(_jpeg, w, frame, roi)
                if data:
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                           + str(len(data)).encode() + b"\r\n\r\n" + data + b"\r\n")
            elif time.monotonic() - last_new > LIVE_IDLE_S:
                return
            await asyncio.sleep(1 / LIVE_FPS)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})
