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
