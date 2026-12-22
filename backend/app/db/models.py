"""Veri modeli (M5.1). SQLite + SQLModel."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def aware(dt: datetime | None) -> datetime | None:
    """Saat dilimi olmayan değerleri yerel saat kabul edip UTC'ye çevirir."""
    if dt is None:
        return None
    return dt.astimezone(UTC)


def utcnow() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    __tablename__ = "users"
    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    password_hash: str
    role: str = "guard"                 # admin | guard | resident
    active: bool = True
    created_at: datetime = Field(default_factory=utcnow)


class Unit(SQLModel, table=True):
    """Daire."""
    __tablename__ = "units"
    id: int | None = Field(default=None, primary_key=True)
    block: str = ""
    number: str
    owner_name: str = ""
    phone: str = ""
    note: str = ""


class Vehicle(SQLModel, table=True):
    __tablename__ = "vehicles"
    id: int | None = Field(default=None, primary_key=True)
    plate: str = Field(index=True)       # normalize edilmiş
    unit_id: int | None = Field(default=None, foreign_key="units.id")
    make_model: str = ""
    color: str = ""
    vtype: str = ""                      # otomobil | suv | ticari | motosiklet
    cover_event_id: int | None = None    # kapak fotoğrafı olarak kullanılan olay (M11)
    active: bool = True
    t_high_override: float | None = None
    note: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class GuestPass(SQLModel, table=True):
    __tablename__ = "guest_passes"
    id: int | None = Field(default=None, primary_key=True)
    plate: str = Field(index=True)
    unit_id: int | None = Field(default=None, foreign_key="units.id")
    kind: str = "single"                 # single (tek seferlik) | timed (süreli)
    valid_from: datetime = Field(default_factory=utcnow)
    valid_to: datetime | None = None
    remaining_uses: int | None = None
    status: str = "active"               # active | used | expired | cancelled
    parking_id: str | None = None        # tek seferlik misafir içerideyken girdiği otopark
    created_by: int | None = None
    note: str = ""
    created_at: datetime = Field(default_factory=utcnow)


class Blacklist(SQLModel, table=True):
    """Kara liste: bu plakaya kapı hiç açılmaz, canlı ekranda sesli uyarı verilir."""
    __tablename__ = "blacklist"
    id: int | None = Field(default=None, primary_key=True)
    plate: str = Field(index=True, unique=True)   # normalize edilmiş
    note: str = ""                       # neden (görevliye gösterilir)
    created_by: int | None = None
    created_at: datetime = Field(default_factory=utcnow)


class Event(SQLModel, table=True):
    __tablename__ = "events"
    id: int | None = Field(default=None, primary_key=True)
    gate_id: str = Field(index=True)
    ts: datetime = Field(default_factory=utcnow, index=True)
    direction: str = "entry"
    read_text: str = ""
    score: float = 0.0
    decision: str = Field(index=True)    # auto_open | suspicious | denied | manual_open | logged
    candidate_kind: str | None = None    # vehicle | guest
    candidate_ref_id: int | None = None
    candidate_plate: str | None = None
    vehicle_id: int | None = Field(default=None, index=True)
    decided_by: str = "system"           # system | user:<id> | telegram:<id>
    reasons: dict = Field(default_factory=dict, sa_column=Column(JSON))
    snapshot_path: str | None = None
    crop_path: str | None = None
    frames: list | None = Field(default=None, sa_column=Column(JSON))   # geçişte modele verilen kareler (M1.10)
    motion_at: datetime | None = None    # kapıda ilk hareket (araç geldi)
    opened_at: datetime | None = None    # bariyere açma komutu gönderildi (otomatik ya da görevli)
    relay_ok: bool | None = None
    resolved: bool = True                # şüpheliler false başlar
    note: str = ""


class FrameRead(SQLModel, table=True):
    __tablename__ = "frame_reads"
    id: int | None = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="events.id", index=True)
    frame_idx: int = 0
    text: str = ""
    char_confs: list = Field(default_factory=list, sa_column=Column(JSON))
    box: list | None = Field(default=None, sa_column=Column(JSON))


class Label(SQLModel, table=True):
    __tablename__ = "labels"
    id: int | None = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="events.id", index=True)
    vote: str                             # yes | no | fix
    true_plate: str | None = None
    true_vehicle_id: int | None = None
    source: str = "web"                   # web | telegram | queue
    user_id: int | None = None
    ts: datetime = Field(default_factory=utcnow)


class Presence(SQLModel, table=True):
    __tablename__ = "presence"
    vehicle_id: int = Field(primary_key=True)
    state: str = "outside"                # inside | outside
    parking_id: str | None = None         # girdiği otopark (çoklu otopark doluluğu)
    changed_at: datetime = Field(default_factory=utcnow)


class AuditLog(SQLModel, table=True):
    __tablename__ = "audit_log"
    id: int | None = Field(default=None, primary_key=True)
    ts: datetime = Field(default_factory=utcnow, index=True)
    user: str = ""
    action: str
    target: str = ""
    detail: dict = Field(default_factory=dict, sa_column=Column(JSON))
