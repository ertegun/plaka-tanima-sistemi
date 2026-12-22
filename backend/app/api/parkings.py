"""Otoparklar: kapasite tanımı ve doluluk (içerideki araç sayısı)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import select

from ..core.config import ParkingCfg, Settings
from ..db.models import AuditLog, GuestPass, Presence, User
from ..db.session import session_scope
from ..services.gate_admin import GATE_ID_RE, write_runtime
from .deps import actor, current_user, require_admin

router = APIRouter(prefix="/api", tags=["parkings"])


def occupancy(settings: Settings) -> list[dict]:
    """Otopark başına içerideki kayıtlı araç ve tek seferlik misafir sayısı. Otoparkı boş ya da silinmiş
    kayıtlar (eski sürümden kalan, otoparksız kapı) ilk otoparka sayılır."""
    lots = settings.parkings
    if not lots:
        return []
    counts = {p.id: {"vehicles": 0, "guests": 0} for p in lots}
    lot = lambda pid: pid if pid in counts else lots[0].id
    with session_scope() as s:
        for pid in s.exec(select(Presence.parking_id).where(Presence.state == "inside")):
            counts[lot(pid)]["vehicles"] += 1
        for pid in s.exec(select(GuestPass.parking_id).where(GuestPass.status == "inside")):
            counts[lot(pid)]["guests"] += 1
    out = []
    for p in lots:
        c = counts[p.id]
        inside = c["vehicles"] + c["guests"]
        out.append({**p.model_dump(), **c, "inside": inside,
                    "free": max(0, p.capacity - inside) if p.capacity else None})
    return out


@router.get("/parkings")
def list_parkings(request: Request, _: User = Depends(current_user)):
    return occupancy(request.app.state.settings)


@router.put("/settings/parkings")
def put_parkings(body: list[ParkingCfg], request: Request, user: User = Depends(require_admin)):
    seen: set[str] = set()
    for p in body:
        p.name = p.name.strip()
        if not GATE_ID_RE.match(p.id) or p.id in seen:
            raise HTTPException(400, f"Geçersiz ya da tekrarlanan otopark kimliği: {p.id!r}")
        if not p.name:
            raise HTTPException(400, "Otopark adı boş olamaz")
        if not 0 <= p.capacity <= 100_000:
            raise HTTPException(400, "Kapasite 0–100000 olmalı")
        seen.add(p.id)
    st = request.app.state
    st.settings.parkings = body
    write_runtime(st.settings, "parkings", [p.model_dump() for p in body])
    with session_scope() as s:
        s.add(AuditLog(user=actor(user), action="parkings_update", detail={"parkings": [p.model_dump() for p in body]}))
        s.commit()
    return occupancy(st.settings)
