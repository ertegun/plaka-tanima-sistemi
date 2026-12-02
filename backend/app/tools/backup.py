"""Yedekleme (M5.7): SQLite veritabanının tutarlı kopyası + isteğe bağlı görüntüler.

Yedekler data/backups/<YYYYMMDD-HHMMSS>-<tür>/ altında: plaka.db, runtime.json (varsa), images.zip (isteğe bağlı).
Türler: gunluk (uygulama her gün kendisi alır), elle, guncelleme (güncelleme öncesi), migration,
geri-yukleme-oncesi. Her türden en yeni `keep` tanesi saklanır.
Geri yükleme uygulama dururken yapılır (deploy/windows/guncelle.ps1 -YedekGeriYukle).

Kullanım:  python -m app.tools.backup [--with-images] [--keep 14] [--etiket elle]
"""
from __future__ import annotations

import argparse
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from ..core.config import Settings, load_settings

KINDS = ("gunluk", "elle", "guncelleme", "migration", "geri-yukleme-oncesi")
_NAME = re.compile(r"^(\d{8}-\d{6})(?:-([a-z-]+))?$")   # eski yedeklerde tür eki yok → elle


def backups_dir(s: Settings) -> Path:
    return s.data_dir / "backups"


def make_backup(s: Settings, kind: str = "elle", keep: int = 14, with_images: bool = False) -> Path:
    if kind not in KINDS:
        raise ValueError(f"Geçersiz yedek türü: {kind}")
    out = backups_dir(s) / f"{datetime.now():%Y%m%d-%H%M%S}-{kind}"
    out.mkdir(parents=True)
    src = sqlite3.connect(s.db_path)
    dst = sqlite3.connect(out / "plaka.db")
    with dst:
        src.backup(dst)          # WAL modunda bile tutarlı kopya
    src.close()
    dst.close()
    if (s.data_dir / "runtime.json").exists():
        shutil.copy2(s.data_dir / "runtime.json", out / "runtime.json")
    if with_images and s.images_dir.exists():
        shutil.make_archive(str(out / "images"), "zip", s.images_dir)
    for old in [b for b in list_backups(s) if b["kind"] == kind][keep:]:
        shutil.rmtree(backups_dir(s) / old["name"], ignore_errors=True)
    return out


def list_backups(s: Settings) -> list[dict]:
    """En yeni önce."""
    root = backups_dir(s)
    items = []
    for p in root.iterdir() if root.exists() else ():
        m = _NAME.match(p.name)
        if not (p.is_dir() and m and (p / "plaka.db").exists()):
            continue
        items.append({"name": p.name, "ts": datetime.strptime(m[1], "%Y%m%d-%H%M%S").isoformat(),
                      "kind": m[2] or "elle", "size": sum(f.stat().st_size for f in p.iterdir() if f.is_file()),
                      "images": (p / "images.zip").exists()})
    return sorted(items, key=lambda b: b["name"], reverse=True)


def has_backup_today(s: Settings, kind: str = "gunluk") -> bool:
    today = f"{datetime.now():%Y%m%d}"
    return any(b["kind"] == kind and b["name"].startswith(today) for b in list_backups(s))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-images", action="store_true")
    ap.add_argument("--keep", type=int, default=14, help="her türden saklanacak yedek sayısı")
    ap.add_argument("--etiket", default="elle", choices=KINDS)
    a = ap.parse_args()
    print(f"Yedek: {make_backup(load_settings(), a.etiket, a.keep, a.with_images)}")


if __name__ == "__main__":
    main()
