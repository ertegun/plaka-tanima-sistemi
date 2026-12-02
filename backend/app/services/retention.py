"""KVKK saklama süresi (M5.5): eski görüntüleri siler, olay kaydını tutar."""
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
