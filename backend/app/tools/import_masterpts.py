"""MasterPTS "Abone Listesi" Excel'ini (xlsx) daire + araç olarak içe aktarır.

Kullanım (backend klasöründe):  python -m app.tools.import_masterpts pts.xlsx [--dry-run]

- Daire, "Ad" sütununun başındaki koddan çıkar: "A02 Eyüp" → blok A, daire 2.
- Aynı plaka varsa güncellenir, aynı blok/daire varsa ona bağlanır; tekrar çalıştırmak güvenlidir.
- Statü=0 ya da Kara Liste=1 olan araçlar pasif kaydedilir.
- TC kimlik no ve e-posta alınmaz (KVKK: bu sistemin işine yaramaz).
openpyxl'e gerek yok: xlsx bir zip içindeki XML dosyalarıdır, standart kütüphaneyle okunur.
"""
from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from sqlmodel import Session, select

from ..db.models import AuditLog, Unit, Vehicle
from ..matching import is_valid_tr, normalize

_M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_UNIT_RE = re.compile(r"^([A-Za-z])\s*0*(\d+)\b\s*(.*)$")


def read_xlsx(path: Path | str) -> list[dict[str, str]]:
    """İlk sayfayı başlık satırına göre dict listesi olarak okur (değerler metin)."""
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{_M}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{_M}t")))
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows: list[dict[str, str]] = []
    for r in sheet.iter(f"{_M}row"):
        cells: dict[str, str] = {}
        for c in r.iter(f"{_M}c"):
            col = re.sub(r"\d", "", c.get("r", ""))
            v, t = c.find(f"{_M}v"), c.get("t")
            if t == "s" and v is not None:
                cells[col] = shared[int(v.text)]
            elif t == "inlineStr":
                cells[col] = "".join(x.text or "" for x in c.iter(f"{_M}t"))
            else:
                cells[col] = v.text if v is not None and v.text else ""
        rows.append(cells)
    if not rows:
        return []
    head = rows[0]
    return [{head[k].strip(): v.strip() for k, v in r.items() if k in head} for r in rows[1:]]


def parse_row(row: dict[str, str]) -> dict | None:
    """Satırı {plate, block, number, owner_name, phone, active, note} yapar; plakasız satır None."""
    plate = normalize(row.get("Plaka", ""))
    if not plate:
        return None
    ad, soyad = row.get("Ad", ""), row.get("Soyad", "")
    block = number = ""
    m = _UNIT_RE.match(ad)
    if m:
        block, number, ad = m.group(1).upper(), m.group(2), m.group(3)
        sm = _UNIT_RE.match(soyad)
        if sm and not sm.group(3):
            soyad = ""   # MasterPTS'te adı bilinmeyenler "A01 A01" diye girilmiş
    owner = " ".join(f"{ad} {soyad}".split())
    active = row.get("Statü", "1") != "0" and row.get("Kara Liste", "0") != "1"
    notes = [row.get("Aciklama", "")]
    if row.get("Kara Liste") == "1":
        notes.append("MasterPTS kara liste")
    return {"plate": plate, "block": block, "number": number, "owner_name": owner,
            "phone": row.get("Telefon", ""), "active": active,
            "note": "; ".join(n for n in notes if n)}


def import_rows(s: Session, rows: list[dict[str, str]], user: str = "import") -> dict:
    stats = {"units_new": 0, "vehicles_new": 0, "vehicles_updated": 0, "skipped": []}
    units = {(u.block, u.number): u for u in s.exec(select(Unit))}
    for row in rows:
        p = parse_row(row)
        if not p:
            continue
        if not is_valid_tr(p["plate"]):
            stats["skipped"].append(p["plate"])
            continue
        unit = None
        if p["number"]:
            unit = units.get((p["block"], p["number"]))
            if not unit:
                unit = Unit(block=p["block"], number=p["number"])
                s.add(unit)
                s.flush()
                units[(unit.block, unit.number)] = unit
                stats["units_new"] += 1
            if p["owner_name"] and not unit.owner_name:   # elle girilmiş bilgi ezilmez
                unit.owner_name = p["owner_name"]
            if p["phone"] and not unit.phone:
                unit.phone = p["phone"]
            s.add(unit)
        v = s.exec(select(Vehicle).where(Vehicle.plate == p["plate"])).first()
        if v:
            stats["vehicles_updated"] += 1
        else:
            v = Vehicle(plate=p["plate"])
            stats["vehicles_new"] += 1
        v.unit_id = unit.id if unit else v.unit_id
        v.active = p["active"]
        if p["note"] and p["note"] not in v.note:
            v.note = f"{v.note}; {p['note']}" if v.note else p["note"]
        s.add(v)
    s.add(AuditLog(user=user, action="import_masterpts",
                   detail={k: v for k, v in stats.items() if k != "skipped"} | {"skipped": len(stats["skipped"])}))
    return stats


def main() -> None:
    from ..core.config import load_settings
    from ..db.session import init_engine

    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="veritabanına yazmadan sonucu göster")
    a = ap.parse_args()

    rows = read_xlsx(a.xlsx)
    s_ = load_settings()
    with Session(init_engine(s_.db_path)) as s:
        stats = import_rows(s, rows)
        if a.dry_run:
            s.rollback()
        else:
            s.commit()
    print(f"{len(rows)} satır: {stats['units_new']} yeni daire, {stats['vehicles_new']} yeni araç, "
          f"{stats['vehicles_updated']} araç güncellendi" + (" (deneme, yazılmadı)" if a.dry_run else ""))
    if stats["skipped"]:
        print("Geçersiz plaka, atlandı:", ", ".join(stats["skipped"]))


if __name__ == "__main__":
    main()
