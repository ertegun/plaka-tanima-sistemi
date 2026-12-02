import sqlite3

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.db.migrations import migrate
from app.tools.backup import has_backup_today, list_backups, make_backup


def test_backup_list_and_prune(tmp_path):
    s = Settings(data_dir=tmp_path)
    sqlite3.connect(s.db_path).execute("CREATE TABLE t(x)").connection.commit()
    (tmp_path / "runtime.json").write_text("{}")
    assert not has_backup_today(s)
    first = make_backup(s, "gunluk")
    assert (first / "plaka.db").exists() and (first / "runtime.json").exists()
    assert has_backup_today(s)
    (tmp_path / "backups" / "20250101-000000").mkdir()          # eski adlandırma: tür eki yok → elle
    (tmp_path / "backups" / "20250101-000000" / "plaka.db").write_bytes(b"x")
    (tmp_path / "backups" / "cop").mkdir()                       # yedek olmayan klasör listelenmez
    kinds = [(b["kind"], b["name"] == first.name) for b in list_backups(s)]
    assert kinds == [("gunluk", True), ("elle", False)]

    import time
    for _ in range(2):
        time.sleep(1.01)                                         # klasör adı saniye çözünürlüklü
        make_backup(s, "gunluk", keep=2)
    names = [b["name"] for b in list_backups(s) if b["kind"] == "gunluk"]
    assert len(names) == 2 and first.name not in names          # en eskisi silindi
    with pytest.raises(ValueError):
        make_backup(s, "bilinmeyen")


def _engine(tmp_path):
    e = create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    with e.begin() as c:
        c.execute(text("CREATE TABLE v(id INTEGER)"))
    return e


def test_migrate_steps_backup_and_rollback(tmp_path):
    e = _engine(tmp_path)
    calls = []
    steps = ["ALTER TABLE v ADD COLUMN a TEXT NOT NULL DEFAULT ''"]
    assert migrate(e, fresh=False, before=lambda: calls.append(1), steps=steps) == 1
    assert calls == [1]
    assert migrate(e, fresh=False, before=lambda: calls.append(1), steps=steps) == 1
    assert calls == [1]                                           # bekleyen adım yoksa yedek alınmaz

    bad = steps + ["ALTER TABLE v ADD COLUMN b TEXT", "BOZUK SQL"]
    with pytest.raises(OperationalError):
        migrate(e, fresh=False, steps=bad)
    with e.connect() as c:
        assert c.execute(text("PRAGMA user_version")).scalar_one() == 2   # 2. adım tamam, 3. geri alındı
    bad2 = bad[:2] + [lambda c: (c.execute(text("ALTER TABLE v ADD COLUMN c TEXT")), 1 / 0)]
    with pytest.raises(ZeroDivisionError):
        migrate(e, fresh=False, steps=bad2)
    with e.connect() as c:
        cols = [r[1] for r in c.execute(text("PRAGMA table_info(v)"))]
        assert cols == ["id", "a", "b"]                           # yarım kalan adımın ALTER'ı da geri alındı

    with pytest.raises(RuntimeError):                             # eski kod, yeni şemalı DB ile açılmaz
        migrate(e, fresh=False, steps=steps)


def test_migrate_fresh_db_skips_steps(tmp_path):
    e = _engine(tmp_path)
    assert migrate(e, fresh=True, steps=["BOZUK SQL"]) == 1
    with e.connect() as c:
        assert c.execute(text("PRAGMA user_version")).scalar_one() == 1
