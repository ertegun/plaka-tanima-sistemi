"""Geçiş kareleri ve kapıda bekleme süresi (M1.10)."""
import time

import numpy as np

from app.vision.pipeline import keep_frame
from app.vision.types import PlateRead
from app.vision.voting import vote


def test_keep_frame_shrinks_and_normalizes_box():
    f = np.zeros((576, 1280, 3), np.uint8)
    k = keep_frame(f, 10.0, PlateRead("34ABC123", [0.9] * 8, box=(640, 288, 960, 576)), 640)
    assert k["jpg"][:2] == b"\xff\xd8" and k["text"] == "34ABC123" and k["conf"] == 0.9
    assert k["box"] == [0.5, 0.5, 0.75, 1.0]
    assert "text" not in keep_frame(f, 10.0, None, 640)


def test_frames_saved_with_timing(client):
    c = client
    c.post("/api/vehicles", json={"plate": "34ABC123"})
    proc = c.app_ref.state.processor
    t0 = time.time() - 4.0
    blank = np.zeros((288, 352, 3), np.uint8)
    frames = [keep_frame(blank, t0 + 0.5, None, 640),
              keep_frame(blank, t0 + 2.0, PlateRead("34ABC123", [0.95] * 8), 640),
              keep_frame(blank, t0 + 2.5, PlateRead("34ABC123", [0.97] * 8), 640)]
    frames[2]["best"] = True
    reads = [PlateRead("34ABC123", [0.95] * 8) for _ in range(6)]
    ev = proc.process("giris", vote(reads), reads, motion_ts=t0, frames=frames)
    row = c.get(f"/api/events/{ev.id}").json()["event"]
    assert row["decision"] == "auto_open"
    assert [f["t"] for f in row["frames"]] == [0.5, 2.0, 2.5]
    assert row["frames"][2]["best"] and "text" not in row["frames"][0]
    assert row["first_plate_s"] == 2.0 and 3.5 < row["recognize_s"] < 5 and 3.5 < row["wait_s"] < 5
    r = c.get(f"/api/images/{row['frames'][1]['path']}")
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"


def test_suspicious_wait_filled_by_later_open(client):
    proc = client.app_ref.state.processor
    from app.services.processor import event_dict
    reads = [PlateRead("06XYZ99", [0.9] * 7) for _ in range(6)]
    t0 = time.time() - 30
    ev = proc.process("giris", vote(reads), reads, motion_ts=t0)
    assert event_dict(ev)["wait_s"] is None and event_dict(ev)["first_plate_s"] is None
    proc.finish_pass(ev.id, t0 + 25.0)   # görevli canlı ekrandan açtı
    row = client.get(f"/api/events/{ev.id}").json()["event"]
    assert row["wait_s"] == 25.0


def test_burst_keeps_pass_frames_and_marks_best(client):
    """Plakasız denemeler dahil geçişteki tüm kareler olaya gider; en güvenli okuma işaretlenir."""
    from app.vision.pipeline import GateWorker

    proc = client.app_ref.state.processor
    cfg = proc.gates["giris"].cfg
    w = GateWorker(cfg, None, proc)
    seq = iter(range(1, 1000))
    w.main.latest = lambda: (np.zeros((288, 352, 3), np.uint8), time.time(), next(seq))
    plates = iter([[]] * 6 + [[PlateRead("06XYZ99", [c] * 7, box=(10, 10, 60, 30))] for c in (0.7, 0.9, 0.8, 0.85, 0.8, 0.8)] * 5)

    class Rec:
        available = True
        def recognize(self, frame, frame_idx=0, ts=0.0):
            return next(plates)
    w.rec, w._settle = Rec(), lambda: None
    cfg.camera.roi = [[0, 0], [1, 0], [1, 1], [0, 1]]
    w._on_motion(time.time())
    w._burst()                      # plaka yok: olay yok, kareler geçişte kalır
    assert len(w._frames) == 6 and proc.gates["giris"].last_event_id is None
    w._burst()
    ev = client.get(f"/api/events/{proc.gates['giris'].last_event_id}").json()["event"]
    fr = ev["frames"]
    assert len(fr) > 6 and not any("text" in f for f in fr[:6])
    assert [f.get("conf") for f in fr if f.get("best")] == [0.9]
    assert ev["first_plate_s"] == fr[6]["t"] and not w._frames
    assert w._pending == (ev["id"], w._pending[1])   # şüpheli: görevlinin açması bekleniyor
