"""Geçiş klibi ve kapıda bekleme süresi (M1.10)."""
import time

import numpy as np

from app.core.config import VideoCfg
from app.vision.clip import ClipRecorder


class FakeReader:
    def __init__(self):
        self.seq = 0

    def latest(self):
        self.seq += 1
        f = np.full((288, 352, 3), self.seq % 255, np.uint8)
        return f, time.time(), self.seq


def _wait(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def _rec(tmp_path, enabled=True, **kw):
    done, opened = [], {"ts": None}
    cfg = VideoCfg(enabled=enabled, width=160, fps=10, pre_s=0.3, post_s=0.2, max_s=kw.get("max_s", 10))
    r = ClipRecorder(FakeReader(), cfg, tmp_path / "tmp", "giris", last_open=lambda: opened["ts"],
                     on_done=lambda *a: done.append(a)).start()
    return r, done, opened


def test_clip_until_open(tmp_path):
    r, done, opened = _rec(tmp_path)
    try:
        time.sleep(0.4)                    # ön-kayıt tamponu dolsun
        t0 = time.time()
        r.begin(t0)
        r.attach(7)
        time.sleep(0.5)
        assert not done                    # açılmadan bitmez
        opened["ts"] = time.time()
        assert _wait(lambda: done)
        eid, path, op = done[0]
        assert eid == 7 and op == opened["ts"]
        assert path.suffix == ".webm" and path.stat().st_size > 0
        assert not r.active
    finally:
        r.stop()


def test_clip_cancel_without_event(tmp_path):
    r, done, _ = _rec(tmp_path)
    try:
        time.sleep(0.2)
        r.begin(time.time())
        time.sleep(0.3)
        r.cancel()
        time.sleep(0.2)
        assert not r.active and not done
        assert not list((tmp_path / "tmp").glob("*.webm"))
    finally:
        r.stop()


def test_disabled_still_tracks_open_time(tmp_path):
    r, done, opened = _rec(tmp_path, enabled=False)
    try:
        r.begin(time.time())
        r.attach(3)
        opened["ts"] = time.time()
        assert _wait(lambda: done)
        assert done[0][0] == 3 and done[0][1] is None and done[0][2] == opened["ts"]
        assert not (tmp_path / "tmp").exists()
    finally:
        r.stop()


def test_old_open_does_not_count(tmp_path):
    r, done, opened = _rec(tmp_path, enabled=False, max_s=0.5)
    try:
        opened["ts"] = time.time() - 5     # önceki araç
        r.begin(time.time())
        r.attach(4)
        assert _wait(lambda: done)         # max_s dolunca açılmadan biter
        assert done[0][2] is None
    finally:
        r.stop()


def test_wait_time_and_clip_on_event(client, tmp_path):
    c = client
    c.post("/api/vehicles", json={"plate": "34ABC123"})
    proc = c.app_ref.state.processor
    from app.services.processor import event_dict
    from app.vision.types import PlateRead
    from app.vision.voting import vote
    reads = [PlateRead("34ABC123", [0.95] * 8) for _ in range(6)]
    ev = proc.process("giris", vote(reads), reads, motion_ts=time.time() - 4.0)
    d = event_dict(ev)
    assert d["decision"] == "auto_open"
    assert 3.5 < d["recognize_s"] < 5 and 3.5 < d["wait_s"] < 5

    clip = tmp_path / "x.webm"
    clip.write_bytes(b"webm")
    proc.finish_pass(ev.id, clip, None)
    row = c.get(f"/api/events/{ev.id}").json()["event"]
    assert row["video_path"].endswith(f"{ev.id}_clip.webm") and not clip.exists()
    r = c.get(f"/api/images/{row['video_path']}")
    assert r.status_code == 200 and r.headers["content-type"] == "video/webm"


def test_suspicious_wait_filled_by_later_open(client):
    proc = client.app_ref.state.processor
    from app.services.processor import event_dict
    from app.vision.types import PlateRead
    from app.vision.voting import vote
    reads = [PlateRead("06XYZ99", [0.9] * 7) for _ in range(6)]
    t0 = time.time() - 30
    ev = proc.process("giris", vote(reads), reads, motion_ts=t0)
    assert event_dict(ev)["wait_s"] is None
    proc.finish_pass(ev.id, None, t0 + 25.0)   # görevli canlı ekrandan açtı
    row = client.get(f"/api/events/{ev.id}").json()["event"]
    assert row["wait_s"] == 25.0


def test_video_setting_toggle(client):
    c = client
    assert c.get("/api/settings/video").json()["enabled"] is False
    v = {**c.get("/api/settings/video").json(), "enabled": True}
    assert c.put("/api/settings/video", json=v).json()["enabled"] is True
    assert c.app_ref.state.settings.video.enabled is True
    assert c.put("/api/settings/video", json={**v, "fps": 99}).status_code == 400
