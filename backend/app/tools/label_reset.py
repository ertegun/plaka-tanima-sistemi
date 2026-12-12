"""Tek seferlik: belirsiz web etiketlerini sıfırla (2026-12-11).

Etiketleme ekranında "Evet" bazen "aday doğru", bazen "okunan doğru" anlamında verildi. Bu yüzden
son etiketi webden gelen ve şu iki durumdan birindeki olayların etiketleri silinir; olaylar
Etiketleme sayfasına geri döner:
  - Hayır (aday mı okunan mı yanlıştı, belli değil)
  - Evet ama okunan ≠ aday (gerçek plaka aday mı okunan mı, belli değil)
Evet + okunan = aday (iki anlamda da doğru) ve Şüpheli kuyruğundan gelen kararlar kalır.
Silmeden önce veritabanı yedeklenir.

Kullanım (backend klasöründe):  python -m app.tools.label_reset            → sadece sayar
                                 python -m app.tools.label_reset --uygula   → yedekler ve siler
"""
from __future__ import annotations

import argparse
import sqlite3

from ..core.config import Settings, load_settings
from .backup import make_backup

_AMBIGUOUS = """
SELECT l.event_id FROM labels l JOIN events e ON e.id = l.event_id
WHERE l.id IN (SELECT max(id) FROM labels GROUP BY event_id) AND l.source = 'web'
  AND (l.vote = 'no' OR (l.vote = 'yes' AND e.read_text IS NOT e.candidate_plate))
"""


def reset_ambiguous(s: Settings, apply: bool) -> int:
    with sqlite3.connect(s.db_path) as c:
        ids = [r[0] for r in c.execute(_AMBIGUOUS)]
    if apply and ids:
        make_backup(s, "elle")
        with sqlite3.connect(s.db_path) as c:
            c.execute(f"DELETE FROM labels WHERE event_id IN ({_AMBIGUOUS})")
    return len(ids)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--uygula", action="store_true", help="yedek al ve sil (yoksa sadece sayar)")
    a = ap.parse_args()
    n = reset_ambiguous(load_settings(), a.uygula)
    print(f"{n} olayın etiketi {'silindi (önce yedek alındı)' if a.uygula else 'silinecek; silmek için --uygula'}")


if __name__ == "__main__":
    main()
