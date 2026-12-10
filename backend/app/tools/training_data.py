"""Eğitim verisi taşıma (M9.1, M9.2): sahadan dışa aktar → geliştirme PC'sine al → OCR eğitim seti kur.

Sahada (servis PC):
    python -m app.tools.training_data export [--since 2026-12-01]
    → data/exports/egitim-<tarih>.zip   (arayüz: Bakım → Eğitim verisi → İndir)

Geliştirme PC'sinde:
    python -m app.tools.training_data import egitim-....zip     → data/training/<site>/
    python -m app.tools.training_data build                      → data/training/ocr/{train,val,test}.csv

Zip içeriği: plaka okunan olaylar (events.jsonl: okuma, kare okumaları, karar, etiket),
kayıtlı plakalar (vehicles.csv: sadece plaka + aktif), plaka kesitleri ve olay fotoğrafları.
Kişisel bilgi (isim, daire, telefon, kullanıcı/parola) dışa aktarılmaz.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

from sqlmodel import Session, col, select

from ..core.config import Settings, load_settings
from ..db.models import Event, FrameRead, Label, Vehicle

FORMAT = 1
AUTO_TRUTH_MIN_SCORE = 0.90   # etiketsiz otomatik açılışlar bu puanın üstündeyse doğru kabul edilir
CROP_PAD = 0.15               # vision.alpr.crop kenar payı; model kutunun kendisini görür
KEEP_EXPORTS = 3


# ---------------------------------------------------------------- dışa aktarma (saha)

def exports_dir(s: Settings) -> Path:
    return s.data_dir / "exports"


def _site_slug(s: Settings) -> str:
    try:
        name = json.loads((s.data_dir / "runtime.json").read_text(encoding="utf-8"))["site"]["name"]
    except (OSError, ValueError, KeyError, TypeError):  # dosya yok, bozuk ya da site.name eksik
        name = "saha"
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ ", "cgiosuCGIOSU-")
    return re.sub(r"[^a-z0-9-]", "", name.translate(tr).lower()) or "saha"


def export(s: Settings, since: datetime | None = None, engine=None) -> Path:
    """Plaka kesiti olan olayları zip'e yazar ve yolunu döner."""
    from ..db import session as dbs

    if engine is None:
        try:
            engine = dbs.engine()               # servis içinden (arayüz)
        except RuntimeError:
            engine = dbs.init_engine(s.db_path)  # komut satırından
    out_dir = exports_dir(s)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"egitim-{_site_slug(s)}-{datetime.now():%Y%m%d-%H%M%S}.zip"
    counts = {"events": 0, "labeled": 0, "crops": 0, "snapshots": 0}

    with Session(engine) as db, zipfile.ZipFile(out, "w") as z:
        q = select(Event).where(col(Event.crop_path).is_not(None)).order_by(Event.id)
        if since:
            q = q.where(Event.ts >= since)
        events = db.exec(q).all()
        ids = [e.id for e in events]
        frames: dict[int, list] = {}
        labels: dict[int, Label] = {}
        for chunk in (ids[i:i + 500] for i in range(0, len(ids), 500)):
            for fr in db.exec(select(FrameRead).where(col(FrameRead.event_id).in_(chunk))
                              .order_by(FrameRead.event_id, FrameRead.frame_idx)):
                frames.setdefault(fr.event_id, []).append(
                    {"frame_idx": fr.frame_idx, "text": fr.text, "char_confs": fr.char_confs, "box": fr.box})
            for lb in db.exec(select(Label).where(col(Label.event_id).in_(chunk)).order_by(Label.ts)):
                labels[lb.event_id] = lb          # en son etiket geçerli

        lines = []
        for e in events:
            crop = s.images_dir / e.crop_path
            if not crop.exists():
                continue                           # saklama süresi dolmuş
            z.write(crop, f"images/{e.crop_path}", compress_type=zipfile.ZIP_STORED)
            counts["crops"] += 1
            snap = s.images_dir / e.snapshot_path if e.snapshot_path else None
            if snap and snap.exists():
                z.write(snap, f"images/{e.snapshot_path}", compress_type=zipfile.ZIP_STORED)
                counts["snapshots"] += 1
            lb = labels.get(e.id)
            counts["labeled"] += lb is not None
            lines.append(json.dumps({
                "id": e.id, "ts": e.ts.isoformat(), "gate_id": e.gate_id, "direction": e.direction,
                "read_text": e.read_text, "score": e.score, "decision": e.decision,
                "candidate_kind": e.candidate_kind, "candidate_plate": e.candidate_plate,
                "decided_by": e.decided_by, "reasons": e.reasons,
                "crop": e.crop_path, "snapshot": e.snapshot_path if snap and snap.exists() else None,
                "frames": frames.get(e.id, []),
                "label": {"vote": lb.vote, "true_plate": lb.true_plate, "source": lb.source,
                          "ts": lb.ts.isoformat()} if lb else None,
            }, ensure_ascii=False))
            counts["events"] += 1
        z.writestr("events.jsonl", "\n".join(lines), compress_type=zipfile.ZIP_DEFLATED)

        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["plate", "active"])
        for v in db.exec(select(Vehicle).order_by(Vehicle.plate)):
            w.writerow([v.plate, int(v.active)])
        z.writestr("vehicles.csv", buf.getvalue(), compress_type=zipfile.ZIP_DEFLATED)

        z.writestr("manifest.json", json.dumps({
            "format": FORMAT, "site": _site_slug(s), "created": datetime.now().isoformat(timespec="seconds"),
            "since": since.isoformat() if since else None, "counts": counts}, ensure_ascii=False, indent=2))

    for old in sorted(out_dir.glob("egitim-*.zip"), reverse=True)[KEEP_EXPORTS:]:
        old.unlink(missing_ok=True)
    return out


# ---------------------------------------------------------------- içe aktarma (geliştirme PC'si)

def training_dir(s: Settings) -> Path:
    return s.data_dir / "training"


def import_zip(s: Settings, zip_path: Path) -> dict:
    """Zip'i data/training/<site>/ altına birleştirir (aynı olay tekrar gelirse yenisi geçerli)."""
    with zipfile.ZipFile(zip_path) as z:
        man = json.loads(z.read("manifest.json"))
        if man.get("format") != FORMAT:
            raise ValueError(f"Desteklenmeyen dışa aktarma biçimi: {man.get('format')}")
        site = re.sub(r"[^a-z0-9-]", "", man["site"]) or "saha"
        root = training_dir(s) / site
        (root / "images").mkdir(parents=True, exist_ok=True)

        recs = _read_events(root / "events.jsonl")
        before = len(recs)
        for line in z.read("events.jsonl").decode("utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                recs[r["id"]] = r

        new_images = 0
        for name in z.namelist():
            if not name.startswith("images/") or name.endswith("/"):
                continue
            target = (root / name).resolve()
            if root.resolve() not in target.parents:
                raise ValueError(f"Geçersiz dosya yolu: {name}")   # zip-slip
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(name) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                new_images += 1
        (root / "vehicles.csv").write_bytes(z.read("vehicles.csv"))

    _write_events(root / "events.jsonl", recs)
    return {"site": site, "events_total": len(recs), "events_new": len(recs) - before,
            "images_new": new_images, "path": str(root)}


def _read_events(p: Path) -> dict[int, dict]:
    if not p.exists():
        return {}
    return {r["id"]: r for r in (json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip())}


def _write_events(p: Path, recs: dict[int, dict]) -> None:
    p.write_text("\n".join(json.dumps(recs[k], ensure_ascii=False) for k in sorted(recs)), encoding="utf-8")


# ---------------------------------------------------------------- eğitim seti (M9.1, M9.2)

def truth(rec: dict, auto_min: float = AUTO_TRUTH_MIN_SCORE) -> tuple[str | None, str | None]:
    """Olayın doğru plakası ve kaynağı: ('34ABC123', 'label' | 'auto') ya da (None, None)."""
    lb = rec.get("label")
    if lb:   # insan kararı her zaman önce gelir; "hayır" ve plaka yoksa doğru bilinmiyor
        return (lb["true_plate"], "label") if lb.get("true_plate") else (None, None)
    if rec.get("decision") == "auto_open" and rec.get("candidate_plate") and (rec.get("score") or 0) >= auto_min:
        return rec["candidate_plate"], "auto"
    return None, None


def split_of(plate: str) -> str:
    """Araç bazlı sızıntısız ayrım: aynı plaka hep aynı kümede (%80 / %10 / %10)."""
    b = int(hashlib.sha1(plate.encode()).hexdigest(), 16) % 10
    return "train" if b < 8 else ("val" if b == 8 else "test")


def _unpad(img):
    """Kayıtlı kesit kutunun her yanına CROP_PAD eklenmiş halidir; modelin gördüğü kutuya geri kırp."""
    h, w = img.shape[:2]
    px, py = round(w * CROP_PAD / (1 + 2 * CROP_PAD)), round(h * CROP_PAD / (1 + 2 * CROP_PAD))
    inner = img[py:h - py, px:w - px]
    return inner if inner.size else img


def build(s: Settings, include_auto: bool = True, auto_min: float = AUTO_TRUTH_MIN_SCORE) -> dict:
    """data/training/*/ altındaki tüm sahalardan fast-plate-ocr biçiminde (image_path, plate_text) CSV üretir."""
    import cv2

    root = training_dir(s)
    out = root / "ocr"
    if out.exists():
        shutil.rmtree(out)
    (out / "crops").mkdir(parents=True)
    rows: dict[str, list[tuple[str, str]]] = {"train": [], "val": [], "test": []}
    stats = {"label": 0, "auto": 0, "no_truth": 0, "skipped": 0, "ocr_wrong": 0}
    plates: set[str] = set()
    for site_dir in sorted(p for p in root.iterdir() if (p / "events.jsonl").exists()):
        for rec in _read_events(site_dir / "events.jsonl").values():
            plate, src = truth(rec, auto_min)
            if not plate:
                stats["no_truth"] += 1
                continue
            if src == "auto" and not include_auto:
                continue
            img = cv2.imread(str(site_dir / "images" / rec["crop"]))
            if img is None or not re.fullmatch(r"[A-Z0-9]{2,10}", plate):
                stats["skipped"] += 1
                continue
            name = f"crops/{site_dir.name}_{rec['id']}.jpg"
            cv2.imwrite(str(out / name), _unpad(img))
            rows[split_of(plate)].append((name, plate))
            stats[src] += 1
            stats["ocr_wrong"] += rec.get("read_text") != plate
            plates.add(plate)
    for split, items in rows.items():
        with open(out / f"{split}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["image_path", "plate_text"])
            w.writerows(items)
    stats.update({k: len(v) for k, v in rows.items()})
    stats["plates"] = len(plates)
    (out / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Eğitim verisi: dışa aktar / içe al / eğitim seti kur")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="sahada: eğitim verisini zip'e yaz")
    e.add_argument("--since", help="bu tarihten sonraki olaylar (YYYY-MM-DD)")
    i = sub.add_parser("import", help="geliştirme PC'sinde: zip'i data/training altına al")
    i.add_argument("zip", type=Path)
    b = sub.add_parser("build", help="OCR eğitim setini kur (train/val/test CSV)")
    b.add_argument("--sadece-etiketli", action="store_true", help="otomatik açılışları doğru kabul etme")
    a = ap.parse_args()
    s = load_settings()
    if a.cmd == "export":
        p = export(s, datetime.fromisoformat(a.since) if a.since else None)
        print(f"Hazır: {p}  ({p.stat().st_size / 1e6:.1f} MB)")
        print(json.loads(zipfile.ZipFile(p).read("manifest.json"))["counts"])
    elif a.cmd == "import":
        print(import_zip(s, a.zip))
    else:
        print(json.dumps(build(s, include_auto=not a.sadece_etiketli), indent=2))


if __name__ == "__main__":
    main()
