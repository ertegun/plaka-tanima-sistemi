"""Veritabanı şema güncellemeleri (M5.1).

SQLite'ın `PRAGMA user_version` değeri uygulanmış adım sayısıdır. Yeni sürümde şema değişirse (sütun ekleme,
veri dönüştürme) MIGRATIONS listesinin SONUNA bir adım eklenir; eski adımlar asla değiştirilmez/silinmez.
Yeni tablo eklemek için adım gerekmez (create_all oluşturur). Her adım kendi işleminde (transaction) çalışır:
hata olursa o adım geri alınır, uygulama açılmaz ve guncelle.ps1 eski sürümle güncelleme öncesi yedeğe döner.
"""
from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy import Connection, Engine, text

log = logging.getLogger(__name__)

# Örnek: "ALTER TABLE vehicle ADD COLUMN renk2 VARCHAR NOT NULL DEFAULT ''"
#        ya da def adim(conn): conn.execute(text("UPDATE ..."))
MIGRATIONS: list[str | Callable[[Connection], None]] = [
    # 1–3: geçiş klibi ve kapıda bekleme süresi (M1.10)
    "ALTER TABLE events ADD COLUMN video_path VARCHAR",
    "ALTER TABLE events ADD COLUMN motion_at DATETIME",
    "ALTER TABLE events ADD COLUMN opened_at DATETIME",
    # 4: video kaldırıldı, yerine geçişteki kareler (video_path sütunu artık kullanılmıyor)
    "ALTER TABLE events ADD COLUMN frames JSON",
    # 5–6: otopark doluluğu
    "ALTER TABLE presence ADD COLUMN parking_id VARCHAR",
    "ALTER TABLE guest_passes ADD COLUMN parking_id VARCHAR",
]


def version(conn: Connection) -> int:
    return conn.execute(text("PRAGMA user_version")).scalar_one()


def migrate(engine: Engine, fresh: bool, before: Callable[[], None] | None = None,
            steps: list | None = None) -> int:
    """Bekleyen adımları uygular, son sürümü döndürür. fresh: tablolar az önce create_all ile güncel şemayla
    oluşturuldu (adım gerekmez). before: bekleyen adım varsa ilk adımdan önce bir kez çağrılır (yedek)."""
    steps = MIGRATIONS if steps is None else steps
    if fresh:
        with engine.begin() as conn:
            conn.execute(text(f"PRAGMA user_version = {len(steps)}"))
        return len(steps)
    with engine.connect() as conn:
        v = version(conn)
    if v > len(steps):
        raise RuntimeError(f"Veritabanı bu sürümden yeni (şema {v} > {len(steps)}). Daha yeni sürümü kurun "
                           "ya da güncelleme öncesi yedeği geri yükleyin.")
    if v < len(steps) and before:
        before()
    for i in range(v, len(steps)):
        log.info("Veritabanı şeması güncelleniyor: %d → %d", i, i + 1)
        with engine.begin() as conn:
            # pysqlite DDL'den önce kendiliğinden BEGIN demez: adım (ALTER dahil) bütün olarak geri alınabilsin
            conn.exec_driver_sql("BEGIN")
            step = steps[i]
            step(conn) if callable(step) else conn.execute(text(step))
            conn.execute(text(f"PRAGMA user_version = {i + 1}"))
    return len(steps)
