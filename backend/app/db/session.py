from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import event, inspect
from sqlmodel import Session, SQLModel, create_engine

from . import models  # noqa: F401  (tabloları kaydeder)
from .migrations import migrate

_engine = None


def init_engine(db_path: Path | str, before_migrate: Callable[[], None] | None = None):
    global _engine
    url = "sqlite://" if str(db_path) == ":memory:" else f"sqlite:///{Path(db_path).as_posix()}"
    kw: dict = {"connect_args": {"check_same_thread": False}}
    if url == "sqlite://":
        from sqlalchemy.pool import StaticPool
        kw["poolclass"] = StaticPool
    _engine = create_engine(url, **kw)

    @event.listens_for(_engine, "connect")
    def _pragmas(dbapi_conn, _):  # WAL: okuma ve yazma birbirini bloklamaz
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    fresh = url == "sqlite://" or not inspect(_engine).has_table("users")
    SQLModel.metadata.create_all(_engine)
    migrate(_engine, fresh, before=before_migrate)
    return _engine


def engine():
    if _engine is None:
        raise RuntimeError("DB başlatılmadı")
    return _engine


@contextmanager
def session_scope() -> Iterator[Session]:
    with Session(engine(), expire_on_commit=False) as s:
        yield s


def get_session() -> Iterator[Session]:   # FastAPI dependency
    with Session(engine(), expire_on_commit=False) as s:
        yield s
