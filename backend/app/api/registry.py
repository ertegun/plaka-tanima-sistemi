"""Daire, araç ve misafir yönetimi (M5.2, M5.3, M10 temel)."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, col, select

from ..db.models import (
    AuditLog,
    Blacklist,
    Event,
    GuestPass,
    Presence,
    Unit,
    User,
    Vehicle,
    aware,
    utcnow,
)
from ..db.session import get_session
from ..matching import is_valid_tr, normalize
from .deps import actor, require_admin

router = APIRouter(prefix="/api", tags=["registry"])


# ---------------- Daireler ----------------
class UnitIn(BaseModel):
    block: str = ""
    number: str
    owner_name: str = ""
    phone: str = ""
    note: str = ""


@router.get("/units")
def list_units(_: User = Depends(require_admin), s: Session = Depends(get_session)):
    units = s.exec(select(Unit).order_by(Unit.block, Unit.number)).all()
    counts: dict[int, int] = {}
    for v in s.exec(select(Vehicle).where(Vehicle.active == True)):
        if v.unit_id:
            counts[v.unit_id] = counts.get(v.unit_id, 0) + 1
    return [{**u.model_dump(), "vehicle_count": counts.get(u.id, 0)} for u in units]


@router.post("/units")
def create_unit(body: UnitIn, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    u = Unit(**body.model_dump())
    s.add(u)
    s.add(AuditLog(user=actor(user), action="unit_create", target=f"{u.block}/{u.number}"))
    s.commit()
    s.refresh(u)
    return u


@router.put("/units/{uid}")
def update_unit(uid: int, body: UnitIn, user: User = Depends(require_admin),
                s: Session = Depends(get_session)):
    u = s.get(Unit, uid)
    if not u:
        raise HTTPException(404)
    for k, v in body.model_dump().items():
        setattr(u, k, v)
    s.add(u)
    s.commit()
    return u


@router.delete("/units/{uid}")
def delete_unit(uid: int, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    u = s.get(Unit, uid)
    if not u:
        raise HTTPException(404)
    if s.exec(select(Vehicle).where(Vehicle.unit_id == uid)).first():
        raise HTTPException(409, "Daireye bağlı araçlar var; önce onları taşıyın veya silin")
    s.delete(u)
    s.add(AuditLog(user=actor(user), action="unit_delete", target=str(uid)))
    s.commit()
    return {"ok": True}


# ---------------- Araçlar ----------------
class VehicleIn(BaseModel):
    plate: str
    unit_id: int | None = None
    make_model: str = ""
    color: str = ""
    vtype: str = ""
    active: bool = True
    t_high_override: float | None = None
    cover_event_id: int | None = None
    note: str = ""


def _check_plate(p: str) -> str:
    n = normalize(p)
    if len(n) < 5:
        raise HTTPException(400, "Plaka çok kısa")
    return n


@router.get("/vehicles")
def list_vehicles(q: str = "", unit_id: int | None = None, _: User = Depends(require_admin),
                  s: Session = Depends(get_session)):
    stmt = select(Vehicle)
    if q:
        stmt = stmt.where(col(Vehicle.plate).contains(normalize(q)))
    if unit_id:
        stmt = stmt.where(Vehicle.unit_id == unit_id)
    vehicles = s.exec(stmt.order_by(Vehicle.plate)).all()
    presence = {p.vehicle_id: p.state for p in s.exec(select(Presence))}
    units = {u.id: u for u in s.exec(select(Unit))}
    out = []
    for v in vehicles:
        u = units.get(v.unit_id) if v.unit_id else None
        last = s.exec(select(Event).where(Event.vehicle_id == v.id)
                      .order_by(col(Event.ts).desc()).limit(1)).first()
        out.append({**v.model_dump(), "valid_tr": is_valid_tr(v.plate),
                    "presence": presence.get(v.id, "unknown"),
                    "unit_label": f"{u.block} {u.number}".strip() if u else "",
                    "owner_name": u.owner_name if u else "",
                    "last_seen": last.ts if last else None})
    return out


@router.post("/vehicles")
def create_vehicle(body: VehicleIn, user: User = Depends(require_admin),
                   s: Session = Depends(get_session)):
    plate = _check_plate(body.plate)
    if s.exec(select(Vehicle).where(Vehicle.plate == plate)).first():
        raise HTTPException(409, "Bu plaka zaten kayıtlı")
    v = Vehicle(**{**body.model_dump(), "plate": plate})
    s.add(v)
    s.add(AuditLog(user=actor(user), action="vehicle_create", target=plate))
    s.commit()
    s.refresh(v)
    return v


@router.put("/vehicles/{vid}")
def update_vehicle(vid: int, body: VehicleIn, user: User = Depends(require_admin),
                   s: Session = Depends(get_session)):
    v = s.get(Vehicle, vid)
    if not v:
        raise HTTPException(404)
    data = body.model_dump()
    data["plate"] = _check_plate(body.plate)
    if data["plate"] != v.plate and (p := s.get(Presence, vid)):
        s.delete(p)     # plaka değişti (araç satıldı/değişti): yeni araç içeride sayılmasın
    for k, val in data.items():
        setattr(v, k, val)
    s.add(v)
    s.add(AuditLog(user=actor(user), action="vehicle_update", target=v.plate))
    s.commit()
    return v


class PresenceIn(BaseModel):
    state: str                           # inside | outside


@router.put("/vehicles/{vid}/presence")
def set_presence(vid: int, body: PresenceIn, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    """Okunmayan giriş/çıkış yüzünden yanlış kalan içeride durumunu düzeltir (otopark doluluğu buna göre sayılır)."""
    v = s.get(Vehicle, vid)
    if not v:
        raise HTTPException(404)
    if body.state not in ("inside", "outside"):
        raise HTTPException(400, "Durum inside ya da outside olmalı")
    p = s.get(Presence, vid) or Presence(vehicle_id=vid)
    p.state, p.changed_at = body.state, utcnow()
    s.add(p)
    s.add(AuditLog(user=actor(user), action="presence_set", target=v.plate, detail={"state": body.state}))
    s.commit()
    return {"ok": True}


@router.delete("/vehicles/{vid}")
def delete_vehicle(vid: int, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    v = s.get(Vehicle, vid)
    if not v:
        raise HTTPException(404)
    s.delete(v)
    if p := s.get(Presence, vid):
        s.delete(p)
    s.add(AuditLog(user=actor(user), action="vehicle_delete", target=v.plate))
    s.commit()
    return {"ok": True}


# ---------------- Misafirler ----------------
class GuestIn(BaseModel):
    plate: str
    unit_id: int | None = None
    kind: str = "single"                 # single | timed
    hours: float | None = 24             # süreli: geçerlilik süresi (saat)
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    remaining_uses: int | None = None
    note: str = ""


@router.get("/guests")
def list_guests(all: bool = False, _: User = Depends(require_admin), s: Session = Depends(get_session)):
    stmt = select(GuestPass).order_by(col(GuestPass.created_at).desc())
    if not all:
        stmt = stmt.where(col(GuestPass.status).in_(["active", "inside"]))
    return s.exec(stmt.limit(500)).all()


@router.post("/guests")
def create_guest(body: GuestIn, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    if body.kind not in ("single", "timed"):
        raise HTTPException(400, "Tür 'single' veya 'timed' olmalı")
    now = utcnow()
    vf = aware(body.valid_from) or now
    vt = aware(body.valid_to) or (vf + timedelta(hours=body.hours or 24))
    if vt <= vf:
        raise HTTPException(400, "Bitiş başlangıçtan sonra olmalı")
    g = GuestPass(plate=_check_plate(body.plate), unit_id=body.unit_id, kind=body.kind,
                  valid_from=vf, valid_to=vt, remaining_uses=body.remaining_uses,
                  created_by=user.id, note=body.note)
    s.add(g)
    s.add(AuditLog(user=actor(user), action="guest_create", target=g.plate,
                   detail={"kind": g.kind, "to": vt.isoformat()}))
    s.commit()
    s.refresh(g)
    return g


@router.post("/guests/{gid}/cancel")
def cancel_guest(gid: int, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    g = s.get(GuestPass, gid)
    if not g:
        raise HTTPException(404)
    g.status = "cancelled"
    s.add(g)
    s.add(AuditLog(user=actor(user), action="guest_cancel", target=g.plate))
    s.commit()
    return g


# ---------------- Kara liste ----------------
class BlacklistIn(BaseModel):
    plate: str
    note: str = ""


@router.get("/blacklist")
def list_blacklist(_: User = Depends(require_admin), s: Session = Depends(get_session)):
    return s.exec(select(Blacklist).order_by(Blacklist.plate)).all()


@router.post("/blacklist")
def create_blacklist(body: BlacklistIn, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    plate = _check_plate(body.plate)
    if s.exec(select(Blacklist).where(Blacklist.plate == plate)).first():
        raise HTTPException(409, "Bu plaka zaten kara listede")
    b = Blacklist(plate=plate, note=body.note.strip(), created_by=user.id)
    s.add(b)
    s.add(AuditLog(user=actor(user), action="blacklist_add", target=plate, detail={"note": b.note}))
    s.commit()
    s.refresh(b)
    return b


@router.delete("/blacklist/{bid}")
def delete_blacklist(bid: int, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    b = s.get(Blacklist, bid)
    if not b:
        raise HTTPException(404)
    s.delete(b)
    s.add(AuditLog(user=actor(user), action="blacklist_remove", target=b.plate))
    s.commit()
    return {"ok": True}
