"""Eğitim verisi: sahada dışa aktar → geliştirme PC'sinde içe al → OCR eğitim seti (M9.1, M9.2)."""
import csv
import json
import zipfile

import cv2
import numpy as np
from sqlmodel import Session

from app.core.config import Settings
from app.db import session as dbs
from app.db.models import Event, FrameRead, Label, Unit, Vehicle
from app.tools import training_data as td


def _img(path, w, h):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((h, w, 3), 128, np.uint8))


def _site(tmp_path):
    s = Settings(data_dir=tmp_path / "saha", secret_key="t")
    s.data_dir.mkdir()
    (s.data_dir / "runtime.json").write_text(json.dumps({"site": {"name": "BGK Park Evleri"}}), encoding="utf-8")
    eng = dbs.init_engine(s.db_path)
    with Session(eng) as db:
        u = Unit(block="A", number="17", owner_name="Gizli Kişi", phone="5551234567")
        db.add(u)
        db.commit()
        db.add(Vehicle(plate="34YP6619", unit_id=u.id))
        cases = [  # (okunan, karar, puan, aday, etiket)
            ("34YP6611", "suspicious", 0.79, "34YP6619", ("yes", "34YP6619")),   # etiketli: doğru = aday
            ("34KH924", "suspicious", 0.68, "34KH9247", ("fix", "34KH9248")),    # düzeltilmiş
            ("34ABC123", "auto_open", 0.97, "34ABC123", None),                   # otomatik etiket
            ("06XY12", "auto_open", 0.85, "06XY12", None),                       # puan düşük: doğru bilinmez
            ("16PQR901", "denied", 0.30, None, ("no", None)),                    # "hayır", plaka yok
        ]
        for i, (read, dec, score, cand, lab) in enumerate(cases, 1):
            e = Event(gate_id="giris", read_text=read, decision=dec, score=score, candidate_plate=cand,
                      crop_path=f"2026/12/07/{i}_plate.jpg", snapshot_path=f"2026/12/07/{i}_full.jpg")
            db.add(e)
            db.commit()
            _img(s.images_dir / e.crop_path, 130, 38)      # 100x30 kutu + int(%15) pay (alpr.crop)
            _img(s.images_dir / e.snapshot_path, 320, 180)
            db.add(FrameRead(event_id=e.id, frame_idx=0, text=read, char_confs=[0.9] * len(read)))
            if lab:
                db.add(Label(event_id=e.id, vote=lab[0], true_plate=lab[1]))
        db.add(Event(gate_id="giris", decision="manual_open"))           # kesitsiz: dışa aktarılmaz
        db.commit()
    return s, eng


def test_export_import_build(tmp_path):
    s, eng = _site(tmp_path)
    z = td.export(s, engine=eng)
    assert z.name.startswith("egitim-bgk-park-evleri-")
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
        assert json.loads(zf.read("manifest.json"))["counts"]["events"] == 5
        blob = b"".join(zf.read(n) for n in ("events.jsonl", "vehicles.csv", "manifest.json"))
    assert "images/2026/12/07/1_plate.jpg" in names and "images/2026/12/07/1_full.jpg" in names
    assert "Gizli".encode() not in blob and b"5551234567" not in blob     # kişisel bilgi yok

    dev = Settings(data_dir=tmp_path / "dev", secret_key="t")
    r = td.import_zip(dev, z)
    assert r["events_new"] == 5 and r["images_new"] == 10
    assert td.import_zip(dev, z)["events_new"] == 0                         # tekrar almak çoğaltmaz

    st = td.build(dev)
    assert (st["label"], st["auto"], st["no_truth"]) == (2, 1, 2)
    rows = []
    for split in ("train", "val", "test"):
        with open(dev.data_dir / "training" / "ocr" / f"{split}.csv", encoding="utf-8") as f:
            rows += [(split, r["image_path"], r["plate_text"]) for r in csv.DictReader(f)]
    assert sorted(p for _, _, p in rows) == ["34ABC123", "34KH9248", "34YP6619"]
    img = cv2.imread(str(dev.data_dir / "training" / "ocr" / rows[0][1]))
    assert img.shape[:2] == (30, 100)                                       # kenar payı kırpıldı
    assert td.build(dev, include_auto=False)["auto"] == 0


def test_split_is_per_plate():
    assert td.split_of("34ABC123") == td.split_of("34ABC123")
    splits = [td.split_of(f"34AB{i:03d}") for i in range(1000)]
    assert 700 < splits.count("train") < 900 and splits.count("val") > 50 and splits.count("test") > 50


def test_api_download(client):
    r = client.get("/api/maintenance/training-export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert client.get("/api/maintenance/training-export?since=dün").status_code == 400
