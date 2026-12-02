"""KVKK saklama süreleri (M5.5): eski görüntüleri, geçiş kayıtlarını ve biten misafir izinlerini siler."""
from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta

from ..core.config import Settings

log = logging.getLogger(__name__)


def labeled_event_ids() -> set[int]:
    from sqlmodel import select

    from ..db.models import Label
    from ..db.session import session_scope
    with session_scope() as s:
        return set(s.exec(select(Label.event_id).distinct()).all())


def purge_records(settings: Settings, now: datetime | None = None) -> int:
    """Etiketsiz geçiş kayıtlarını event_retention_days, etiketlileri label_retention_days
    sonra siler; biten misafir izinlerini event_retention_days sonra siler. Silinen satır sayısı."""
    from sqlalchemy import and_, delete, or_
    from sqlmodel import col, select

    from ..db.models import Event, FrameRead, GuestPass, Label, utcnow
    from ..db.session import session_scope
    now = now or utcnow()
    ev_cut = now - timedelta(days=settings.event_retention_days)
    lb_cut = now - timedelta(days=settings.label_retention_days)
    old = select(Event.id).where(or_(and_(Event.ts < ev_cut, col(Event.id).not_in(select(Label.event_id))),
                                     Event.ts < lb_cut))
    with session_scope() as s:
        ids = list(s.exec(old).all())       # önce listele: etiketler silinince alt sorgu değişir
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for model in (FrameRead, Label):
                s.exec(delete(model).where(col(model.event_id).in_(chunk)))
            s.exec(delete(Event).where(col(Event.id).in_(chunk)))
        guests = s.exec(delete(GuestPass).where(or_(
            col(GuestPass.valid_to) < ev_cut,
            and_(GuestPass.status != "active", GuestPass.created_at < ev_cut)))).rowcount
        s.commit()
    if ids or guests:
        log.info("Saklama süresi: %d geçiş kaydı, %d misafir izni silindi", len(ids), guests)
    return len(ids) + guests


def purge_images(settings: Settings, now: datetime | None = None, keep: set[int] | None = None) -> int:
    """images/YYYY/MM/DD klasörlerinden süresi dolanları siler; etiketli olayların
    görüntüleri (eğitim verisi) kalır. Silinen dosya sayısını döner."""
    now = now or datetime.now()
    limit = (now - timedelta(days=settings.retention_days)).date()
    if keep is None:
        keep = labeled_event_ids()
    removed = 0
    root = settings.images_dir
    for day_dir in root.glob("*/*/*"):
        try:
            y, m, d = (int(p) for p in day_dir.relative_to(root).parts)
        except ValueError:
            continue
        if datetime(y, m, d).date() >= limit:
            continue
        for f in day_dir.iterdir():
            eid = f.name.split("_", 1)[0]       # {olay_id}_full.jpg / {olay_id}_plate.jpg
            if eid.isdigit() and int(eid) in keep:
                continue
            if f.is_dir():
                shutil.rmtree(f, ignore_errors=True)
            else:
                f.unlink(missing_ok=True)
            removed += 1
        if not any(day_dir.iterdir()):
            day_dir.rmdir()
    if removed:
        log.info("Saklama süresi: %d eski görüntü silindi (etiketliler korundu)", removed)
    return removed
