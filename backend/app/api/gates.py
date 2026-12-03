"""Kapılar: durum, manuel açma, canlı kare (M6.2, M6.4, M4.5)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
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


@router.get("/{gate_id}/snapshot.jpg")
def snapshot(gate_id: str, request: Request, roi: bool = True, _: User = Depends(current_user)):
    import cv2

    w = request.app.state.workers.get(gate_id)
    frame = w.snapshot() if w else None
    if frame is None:
        raise HTTPException(503, "Kamera görüntüsü yok")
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
    if not ok:
        raise HTTPException(500, "Görüntü kodlanamadı")
    return Response(buf.tobytes(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})
