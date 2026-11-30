"""KVKK saklama süresi (M5.5): eski görüntüleri siler, olay kaydını tutar."""
from __future__ import annotations

import logging
import shutil
from datetime import datetime, timedelta

from ..core.config import Settings

log = logging.getLogger(__name__)


def purge_images(settings: Settings, now: datetime | None = None) -> int:
    """images/YYYY/MM/DD klasörlerinden süresi dolanları siler. Silinen gün sayısını döner."""
    now = now or datetime.now()
    limit = (now - timedelta(days=settings.retention_days)).date()
    removed = 0
    root = settings.images_dir
    for day_dir in root.glob("*/*/*"):
        try:
            y, m, d = (int(p) for p in day_dir.relative_to(root).parts)
            if datetime(y, m, d).date() < limit:
                shutil.rmtree(day_dir, ignore_errors=True)
                removed += 1
        except ValueError:
            continue
    if removed:
        log.info("Saklama süresi: %d günlük görüntü klasörü silindi", removed)
    return removed
