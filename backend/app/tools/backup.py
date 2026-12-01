"""Yedekleme (M5.7): SQLite veritabanının tutarlı kopyası + isteğe bağlı görüntüler.

Kullanım:  python -m app.tools.backup [--with-images] [--keep 14]
Windows Görev Zamanlayıcı veya Linux cron ile günlük çalıştırılabilir.
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
from datetime import datetime

from ..core.config import load_settings


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-images", action="store_true")
    ap.add_argument("--keep", type=int, default=14, help="saklanacak yedek sayısı")
    a = ap.parse_args()

    s = load_settings()
    out_root = s.data_dir / "backups"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = out_root / stamp
    out.mkdir(parents=True, exist_ok=True)

    src = sqlite3.connect(s.db_path)
    dst = sqlite3.connect(out / "plaka.db")
    with dst:
        src.backup(dst)          # WAL modunda bile tutarlı kopya
    src.close()
    dst.close()
    for extra in ("runtime.json",):
        if (s.data_dir / extra).exists():
            shutil.copy2(s.data_dir / extra, out / extra)
    if a.with_images and s.images_dir.exists():
        shutil.make_archive(str(out / "images"), "zip", s.images_dir)

    backups = sorted(p for p in out_root.iterdir() if p.is_dir())
    for old in backups[: max(0, len(backups) - a.keep)]:
        shutil.rmtree(old, ignore_errors=True)
    print(f"Yedek: {out}")


if __name__ == "__main__":
    main()
