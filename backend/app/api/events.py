"""Olaylar, şüpheli kuyruğu, etiketleme ve görüntüler (M5.4, M6.3, M8 temel)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import Session, col, func, select

from ..db.models import Event, FrameRead, Label, User, Vehicle, aware
from ..db.session import get_session
from ..matching import normalize
from ..services.processor import with_owner
from .deps import actor, current_user, require_admin

router = APIRouter(prefix="/api", tags=["events"])


@router.get("/events")
def list_events(gate_id: str | None = None, decision: str | None = None, plate: str = "",
                since: datetime | None = None, until: datetime | None = None,
                unlabeled: bool = False, limit: int = 100, offset: int = 0,
                _: User = Depends(current_user), s: Session = Depends(get_session)):
    stmt = select(Event)
    if gate_id:
        stmt = stmt.where(Event.gate_id == gate_id)
    if decision:
        stmt = stmt.where(col(Event.decision).in_(decision.split(",")))
    if plate:
        p = normalize(plate)
        stmt = stmt.where(col(Event.read_text).contains(p) | col(Event.candidate_plate).contains(p))
    if since:
        stmt = stmt.where(Event.ts >= aware(since))
    if until:
        stmt = stmt.where(Event.ts <= aware(until))
    if unlabeled:
        labeled = select(Label.event_id)
        stmt = stmt.where(col(Event.id).not_in(labeled)).where(Event.read_text != "")
    total = s.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = s.exec(stmt.order_by(col(Event.ts).desc()).offset(offset).limit(min(limit, 500))).all()
    return {"total": total, "items": with_owner(s, rows)}


@router.get("/events/{eid}")
def get_event(eid: int, _: User = Depends(current_user), s: Session = Depends(get_session)):
    ev = s.get(Event, eid)
    if not ev:
        raise HTTPException(404)
    reads = s.exec(select(FrameRead).where(FrameRead.event_id == eid).order_by(FrameRead.frame_idx)).all()
    labels = s.exec(select(Label).where(Label.event_id == eid)).all()
    return {"event": with_owner(s, [ev])[0], "reads": reads, "labels": labels}


@router.get("/queue")
def suspicious_queue(_: User = Depends(current_user), s: Session = Depends(get_session)):
    return with_owner(s, s.exec(select(Event).where(Event.decision == "suspicious", Event.resolved == False)
                                .order_by(col(Event.ts).desc()).limit(100)).all())


class ResolveIn(BaseModel):
    approve: bool
    true_plate: str | None = None


@router.post("/events/{eid}/resolve")
def resolve(eid: int, body: ResolveIn, request: Request, user: User = Depends(require_admin)):
    try:
        return request.app.state.processor.resolve(eid, body.approve, actor(user), user.id,
                                                   source="queue", true_plate=body.true_plate)
    except KeyError:
        raise HTTPException(404) from None


class LabelIn(BaseModel):
    vote: str                 # yes | no | fix
    true_plate: str | None = None
    true_vehicle_id: int | None = None


@router.post("/events/{eid}/label")
def label(eid: int, body: LabelIn, user: User = Depends(require_admin), s: Session = Depends(get_session)):
    """M8.1: 'Bu araç bu plaka mıydı?' Evet / Hayır / Düzelt."""
    ev = s.get(Event, eid)
    if not ev:
        raise HTTPException(404)
    if body.vote not in ("yes", "no", "fix"):
        raise HTTPException(400, "vote: yes | no | fix")
    true_plate = normalize(body.true_plate) if body.true_plate else None
    true_vid = body.true_vehicle_id
    if body.vote == "yes":
        true_plate, true_vid = ev.candidate_plate, ev.vehicle_id
    elif body.vote == "fix":
        if true_vid and not true_plate:
            v = s.get(Vehicle, true_vid)
            true_plate = v.plate if v else None
        if not true_plate:
            raise HTTPException(400, "Düzeltme için doğru plaka veya araç gerekli")
        if not true_vid:
            v = s.exec(select(Vehicle).where(Vehicle.plate == true_plate)).first()
            true_vid = v.id if v else None
    lb = Label(event_id=eid, vote=body.vote, true_plate=true_plate, true_vehicle_id=true_vid,
               source="web", user_id=user.id)
    s.add(lb)
    s.commit()
    s.refresh(lb)
    return lb


@router.get("/labels/stats")
def label_stats(_: User = Depends(current_user), s: Session = Depends(get_session)):
    rows = s.exec(select(Label.vote, func.count()).group_by(Label.vote)).all()
    by_vote = {v: c for v, c in rows}
    total_events = s.exec(select(func.count()).select_from(Event).where(Event.read_text != "")).one()
    return {"by_vote": by_vote, "labeled": sum(by_vote.values()), "events_with_read": total_events}


@router.get("/images/{path:path}")
def image(path: str, request: Request, _: User = Depends(current_user)):
    root: Path = request.app.state.settings.images_dir.resolve()
    f = (root / path).resolve()
    if root not in f.parents or not f.is_file():
        raise HTTPException(404)
    media = {".webm": "video/webm", ".mp4": "video/mp4"}.get(f.suffix.lower(), "image/jpeg")
    return FileResponse(f, media_type=media)
