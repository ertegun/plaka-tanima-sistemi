"""Kapı / kamera / röle / ROI ayarları (M6.7). Sadece admin."""
from __future__ import annotations

import asyncio
import base64

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..core.config import GateCfg, RelayCfg
from ..db.models import AuditLog, User
from ..db.session import session_scope
from ..relay.client import list_hid_relays, list_serial_ports, make_relay
from ..services.gate_admin import probe_camera, validate_gate
from .deps import actor, require_admin

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _audit(user: User, action: str, target: str, detail: dict | None = None) -> None:
    with session_scope() as s:
        s.add(AuditLog(user=actor(user), action=action, target=target, detail=detail or {}))
        s.commit()


def _redact(cfg: GateCfg) -> dict:
    """Denetim kaydına parola/token yazma."""
    d = cfg.model_dump(mode="json")
    d["relay"]["token"] = "***" if d["relay"].get("token") else ""
    for k in ("sub_url", "main_url"):
        u = d["camera"].get(k, "")
        if "@" in u and "://" in u:
            scheme, rest = u.split("://", 1)
            d["camera"][k] = f"{scheme}://***@{rest.split('@', 1)[1]}"
    return d


@router.get("/gates")
def list_gate_configs(request: Request, _: User = Depends(require_admin)):
    return [g.model_dump(mode="json") for g in request.app.state.settings.gates]


@router.post("/gates")
def create_gate(body: GateCfg, request: Request, user: User = Depends(require_admin)):
    st = request.app.state
    if st.settings.gate(body.id):
        raise HTTPException(409, "Bu kimlikte bir kapı zaten var")
    try:
        cfg = st.gate_manager.upsert(body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    _audit(user, "gate_create", cfg.id, _redact(cfg))
    return cfg


@router.put("/gates/{gate_id}")
def update_gate(gate_id: str, body: GateCfg, request: Request, user: User = Depends(require_admin)):
    st = request.app.state
    if body.id != gate_id:
        raise HTTPException(400, "Kapı kimliği değiştirilemez")
    if not st.settings.gate(gate_id):
        raise HTTPException(404, "Kapı yok")
    try:
        cfg = st.gate_manager.upsert(body)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    _audit(user, "gate_update", cfg.id, _redact(cfg))
    return cfg


@router.delete("/gates/{gate_id}")
def delete_gate(gate_id: str, request: Request, user: User = Depends(require_admin)):
    st = request.app.state
    if not st.settings.gate(gate_id):
        raise HTTPException(404, "Kapı yok")
    st.gate_manager.delete(gate_id)
    _audit(user, "gate_delete", gate_id)
    return {"ok": True}


class CameraTestIn(BaseModel):
    url: str


@router.post("/camera-test")
async def camera_test(body: CameraTestIn, _: User = Depends(require_admin)):
    url = body.url.strip()
    if not url:
        raise HTTPException(400, "Adres boş")
    r = await asyncio.to_thread(probe_camera, url)
    if not r.get("ok"):
        return {"ok": False, "error": r.get("error", "bilinmeyen hata")}
    img = r.get("jpeg")
    return {"ok": True, "width": r["width"], "height": r["height"],
            "image": f"data:image/jpeg;base64,{base64.b64encode(img).decode()}" if img else None}


@router.get("/relay-devices")
def relay_devices(_: User = Depends(require_admin)):
    return {"usb_hid": list_hid_relays(), "serial": list_serial_ports()}


@router.post("/relay-test")
def relay_test(body: RelayCfg, user: User = Depends(require_admin)):
    """Kaydetmeden önce seçilen röleyi bir kez çektirir (bariyer açılır)."""
    try:
        validate_gate(GateCfg(id="test", name="test", relay=body))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    res = make_relay(body).open(body.pulse_ms)
    _audit(user, "relay_test", body.url, {"ok": res.ok, "detail": res.detail})
    return {"ok": res.ok, "detail": res.detail}
