import sqlite3

from app.core.config import Settings
from app.tools.backup import list_backups
from app.tools.label_reset import reset_ambiguous


def test_reset_ambiguous(tmp_path):
    s = Settings(data_dir=tmp_path)
    c = sqlite3.connect(s.db_path)
    c.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, read_text TEXT, candidate_plate TEXT)")
    c.execute("CREATE TABLE labels(id INTEGER PRIMARY KEY, event_id INT, vote TEXT, source TEXT)")
    c.executemany("INSERT INTO events VALUES (?,?,?)", [
        (1, "34AB123", "34AB123"),   # evet, okunan = aday → kalır
        (2, "34AB12", "34AB123"),    # evet, okunan ≠ aday → silinir
        (3, "11111", "34AB123"),     # hayır (web) → silinir
        (4, "34XY99", "34AB123"),    # hayır (kuyruk) → kalır
        (5, "34AB12", "34AB123"),    # önce web evet, sonra düzeltme → kalır
    ])
    c.executemany("INSERT INTO labels(event_id, vote, source) VALUES (?,?,?)", [
        (1, "yes", "web"), (2, "no", "queue"), (2, "yes", "web"), (3, "no", "web"),
        (4, "no", "queue"), (5, "yes", "web"), (5, "fix", "web"),
    ])
    c.commit()
    c.close()

    assert reset_ambiguous(s, apply=False) == 2
    assert not list_backups(s)
    assert reset_ambiguous(s, apply=True) == 2
    assert len(list_backups(s)) == 1
    left = sqlite3.connect(s.db_path).execute("SELECT DISTINCT event_id FROM labels ORDER BY 1").fetchall()
    assert left == [(1,), (4,), (5,)]
