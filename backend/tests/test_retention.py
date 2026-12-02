from datetime import datetime

from app.core.config import Settings
from app.services.retention import purge_images


def test_purge_keeps_labeled(tmp_path):
    s = Settings(data_dir=tmp_path, retention_days=30)
    old = s.images_dir / "2026/01/01"
    new = s.images_dir / "2026/12/01"
    for d in (old, new):
        d.mkdir(parents=True)
    for n in ("5_full.jpg", "5_plate.jpg", "7_full.jpg", "7_plate.jpg"):
        (old / n).write_bytes(b"x")
    (new / "9_full.jpg").write_bytes(b"x")

    assert purge_images(s, now=datetime(2026, 12, 2), keep={5}) == 2
    assert sorted(p.name for p in old.iterdir()) == ["5_full.jpg", "5_plate.jpg"]
    assert (new / "9_full.jpg").exists()

    assert purge_images(s, now=datetime(2026, 12, 2), keep=set()) == 2
    assert not old.exists()          # boşalan gün klasörü de silinir


def test_labeled_ids_from_db():
    from app.db.models import Event, Label
    from app.db.session import init_engine, session_scope
    from app.services.retention import labeled_event_ids

    init_engine(":memory:")
    with session_scope() as s:
        s.add(Event(id=1, gate_id="g", decision="suspicious"))
        s.add(Event(id=2, gate_id="g", decision="suspicious"))
        s.add(Label(event_id=1, vote="yes"))
        s.add(Label(event_id=1, vote="fix", true_plate="34ABC123"))
        s.commit()
    assert labeled_event_ids() == {1}


def test_purge_records(tmp_path):
    from datetime import UTC, timedelta

    from sqlmodel import select

    from app.db.models import Event, FrameRead, GuestPass, Label
    from app.db.session import init_engine, session_scope
    from app.services.retention import purge_records

    now = datetime(2026, 12, 2, tzinfo=UTC)
    ago = lambda d: now - timedelta(days=d)  # noqa: E731
    init_engine(":memory:")
    with session_scope() as s:
        for eid, days in ((1, 400), (2, 400), (3, 800), (4, 10)):
            s.add(Event(id=eid, gate_id="g", decision="auto_open", ts=ago(days)))
        s.commit()
        s.add(FrameRead(event_id=1, text="34ABC123"))
        s.add(Label(event_id=2, vote="yes"))      # etiketli, 400 gün: kalır
        s.add(Label(event_id=3, vote="no"))       # etiketli, 800 gün: gider
        s.add(GuestPass(id=1, plate="34A1", valid_to=ago(400)))                       # gider
        s.add(GuestPass(id=2, plate="34A2", status="used", created_at=ago(400)))      # gider
        s.add(GuestPass(id=3, plate="34A3", created_at=ago(400)))                     # aktif, süresiz: kalır
        s.add(GuestPass(id=4, plate="34A4", valid_to=ago(10), status="expired"))      # yeni: kalır
        s.commit()

    s_ = Settings(data_dir=tmp_path)
    assert purge_records(s_, now=now) == 4
    with session_scope() as s:
        assert sorted(s.exec(select(Event.id)).all()) == [2, 4]
        assert s.exec(select(FrameRead)).all() == []
        assert [lb.event_id for lb in s.exec(select(Label)).all()] == [2]
        assert sorted(s.exec(select(GuestPass.id)).all()) == [3, 4]
    assert purge_records(s_, now=now) == 0
