"""Geçiş işleyici: oylanmış okuma → aday listesi → karar → röle → kayıt → yayın.

Kamera hattı, simülasyon ucu ve görsel yükleme aynı yolu kullanır.
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, col, select

from ..core.config import GateCfg, Settings
from ..db.models import (
    AuditLog,
    Blacklist,
    Event,
    FrameRead,
    GuestPass,
    Label,
    Presence,
    Unit,
    Vehicle,
    aware,
    utcnow,
)
from ..db.session import session_scope
from ..decision.engine import AUTO_OPEN, LOGGED, SUSPICIOUS, Context, Decision, decide
from ..matching import Candidate, normalize
from ..matching.matcher import similarity
from ..relay.client import BaseRelay, make_relay
from ..vision.types import PlateRead, VoteResult
from .bus import bus

log = logging.getLogger(__name__)

# Bekleyen/park eden araç veya sabit bir nesne birkaç saniyede bir yeni olay üretiyordu (saha verisinde olayların ~1/3'ü).
# Aynı kapıda bu süre içinde benzer okuma (≥ REPEAT_SIM) tekrar sayılır; pencere her tekrarda uzar. Aynı aday yetmez:
# kayıtsız farklı araçların en yakın adayı çoğu zaman aynıdır.
REPEAT_S = 60.0
REPEAT_SIM = 0.6


@dataclass
class GateState:
    cfg: GateCfg
    relay: BaseRelay
    last_open_ts: float | None = None
    last_open_ref: tuple[str, int | None] | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    camera_online: bool = False
    last_event_id: int | None = None
    recent: tuple[float, str, float] | None = None   # son geçiş: (zaman, okuma, kayıtlı skor)


def with_owner(s: Session, events: list[Event]) -> list[dict]:
    """Olaylara eşleşen aracın/misafirin dairesini ve sahibini ekler (tablolarda isimden tanımak için)."""
    vids = {e.vehicle_id for e in events if e.vehicle_id}
    gids = {e.candidate_ref_id for e in events if e.candidate_kind == "guest" and e.candidate_ref_id}
    v_unit = dict(s.exec(select(Vehicle.id, Vehicle.unit_id).where(col(Vehicle.id).in_(vids))).all()) if vids else {}
    g_unit = dict(s.exec(select(GuestPass.id, GuestPass.unit_id).where(col(GuestPass.id).in_(gids))).all()) if gids else {}
    uids = {u for u in [*v_unit.values(), *g_unit.values()] if u}
    units = {u.id: u for u in s.exec(select(Unit).where(col(Unit.id).in_(uids)))} if uids else {}
    bids = {e.candidate_ref_id for e in events if e.candidate_kind == "blacklist" and e.candidate_ref_id}
    b_note = dict(s.exec(select(Blacklist.id, Blacklist.note).where(col(Blacklist.id).in_(bids))).all()) if bids else {}
    out = []
    for e in events:
        uid = g_unit.get(e.candidate_ref_id) if e.candidate_kind == "guest" else v_unit.get(e.vehicle_id)
        u = units.get(uid)
        owner = u.owner_name if u else ""
        if e.candidate_kind == "blacklist":
            owner = " · ".join(filter(None, ["KARA LİSTE", b_note.get(e.candidate_ref_id, "")]))
        out.append({**e.model_dump(mode="json"), "unit_label": f"{u.block} {u.number}".strip() if u else "",
                    "owner_name": owner, **timing(e)})
    return out


def _secs(a: datetime | None, b: datetime | None) -> float | None:
    return round((aware(b) - aware(a)).total_seconds(), 1) if a and b else None


def timing(e: Event) -> dict:
    """Kapıda geçen süreler (sn): ilk hareketten plakanın ilk görüldüğü kareye, karara (tanıma) ve bariyerin
    açılmasına (bekleme)."""
    seen = next((f["t"] for f in e.frames or [] if f.get("text")), None) if e.motion_at else None
    return {"first_plate_s": seen, "recognize_s": _secs(e.motion_at, e.ts),
            "wait_s": _secs(e.motion_at, e.opened_at)}


def _dt(ts: float | None) -> datetime | None:
    return datetime.fromtimestamp(ts, UTC) if ts else None


def event_dict(e: Event) -> dict:
    with session_scope() as s:
        return with_owner(s, [e])[0]


class Processor:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.gates: dict[str, GateState] = {
            g.id: GateState(cfg=g, relay=make_relay(g.relay)) for g in settings.gates
        }

    # ---------- aday listesi (R4, R5) ----------
    def load_candidates(self, s: Session, now: datetime | None = None) -> list[Candidate]:
        now = now or utcnow()
        out: list[Candidate] = []
        for v in s.exec(select(Vehicle).where(Vehicle.active == True)):
            out.append(Candidate(v.plate, kind="vehicle", ref_id=v.id, vehicle_id=v.id,
                                 t_high_override=v.t_high_override, meta={"unit_id": v.unit_id}))
        for b in s.exec(select(Blacklist)):
            out.append(Candidate(b.plate, kind="blacklist", ref_id=b.id, meta={"note": b.note}))
        for gp in s.exec(select(GuestPass).where(GuestPass.status.in_(["active", "inside"]))):
            if gp.valid_from and gp.valid_from > now:
                continue
            if gp.valid_to and gp.valid_to < now:
                gp.status = "expired"
                s.add(gp)
                continue
            out.append(Candidate(gp.plate, kind="guest", ref_id=gp.id,
                                 meta={"unit_id": gp.unit_id, "guest_kind": gp.kind,
                                       "status": gp.status}))
        s.commit()
        return out

    def _inside(self, s: Session) -> set[int]:
        return {p.vehicle_id for p in s.exec(select(Presence).where(Presence.state == "inside"))}

    # ---------- ana akış ----------
    def process(self, gate_id: str, vote: VoteResult, reads: list[PlateRead] | None = None,
                frame=None, crop=None, direction: str | None = None,
                motion_ts: float | None = None, dedup: bool = False,
                frames: list[dict] | None = None) -> Event | None:
        """dedup=True (kamera hattı): açmayan ve öncekinden iyi olmayan tekrar okuma kaydedilmez, None döner.
        frames: bu geçişte modele verilen kareler (pipeline.keep_frame), olay detayında peş peşe oynatılır."""
        gs = self.gates[gate_id]
        g = gs.cfg
        unsure = False
        if direction is None:
            if g.direction == "both":
                unsure = vote.direction is None   # hareketten yön çıkmadı (az kare, araç yavaş)
                direction = "exit" if vote.direction == "leave" else "entry"
            else:
                direction = "exit" if g.direction == "exit" else "entry"

        with gs.lock, session_scope() as s:
            cands = self.load_candidates(s)
            ctx = Context(gate=g, now=time.time(), last_open_ts=gs.last_open_ts,
                          last_open_ref=gs.last_open_ref, inside=self._inside(s), direction=direction)
            d = decide(vote, cands, self.settings.decision, ctx)
            if unsure:
                # Yön belirsizse içeride bilinen kayıtlı araç çıkıyordur (exit'te anti-passback adayı elemez)
                dx = decide(vote, cands, self.settings.decision, replace(ctx, direction="exit"))
                if dx.candidate and dx.candidate.vehicle_id in ctx.inside:
                    direction, ctx, d = "exit", replace(ctx, direction="exit"), dx
                    d.reasons["direction_from"] = "presence"
            self._guest_rules(d, direction)
            if dedup and d.action != AUTO_OPEN and self._is_repeat(gs, vote.text, d.score, ctx.now):
                return None
            gs.recent = (ctx.now, vote.text, d.score)

            ev = Event(gate_id=g.id, direction=direction, read_text=vote.text, score=d.score,
                       decision=d.action, reasons=d.reasons, motion_at=_dt(motion_ts),
                       resolved=d.action != SUSPICIOUS)
            if d.candidate:
                c = d.candidate
                ev.candidate_kind, ev.candidate_ref_id = c.kind, c.ref_id
                ev.candidate_plate, ev.vehicle_id = c.plate, c.vehicle_id
            s.add(ev)
            s.commit()
            s.refresh(ev)

            for r in reads or []:
                s.add(FrameRead(event_id=ev.id, frame_idx=r.frame_idx, text=r.text,
                                char_confs=r.char_confs, box=list(r.box) if r.box else None))
            ev.snapshot_path, ev.crop_path = self._save_images(ev, frame, crop)
            if frames:
                ev.frames = self._save_frames(ev, frames, motion_ts)

            if d.action == AUTO_OPEN:
                res = gs.relay.open(g.relay.pulse_ms)
                ev.relay_ok, ev.opened_at = res.ok, utcnow()
                if not res.ok:
                    ev.reasons = {**ev.reasons, "relay_error": res.detail}
                gs.last_open_ts, gs.last_open_ref = time.time(), (d.candidate.kind, d.candidate.ref_id)
            wrong_way = any(r["rule"] == "wrong_way" for r in d.reasons["rules"])
            if d.action in (AUTO_OPEN, LOGGED) and d.candidate and not wrong_way:
                self._after_pass(s, d.candidate, direction, g.parking)
            s.add(ev)
            s.commit()
            s.refresh(ev)
            gs.last_event_id = ev.id

        log.info("[%s] %s → %s (%.2f) %s", g.id, vote.text, d.action, d.score,
                 d.candidate.plate if d.candidate else "-")
        bus.publish("event", event_dict(ev))
        return ev

    @staticmethod
    def _is_repeat(gs: GateState, text: str, score: float, now: float) -> bool:
        r = gs.recent
        if not r or now - r[0] >= REPEAT_S or score > r[2] or similarity(text, r[1])[0] < REPEAT_SIM:
            return False
        gs.recent = (now, text, r[2])
        log.info("[%s] %s → tekrar, kaydedilmedi (%.2f)", gs.cfg.id, text, score)
        return True

    def _guest_rules(self, d: Decision, direction: str) -> None:
        c = d.candidate
        if not c or c.kind != "guest":
            return
        if direction == "entry" and c.meta.get("guest_kind") == "single" \
                and c.meta.get("status") == "inside" and d.action == AUTO_OPEN:
            d.action = SUSPICIOUS
            d.reasons["rules"].append({"rule": "guest_single_already_inside"})

    def _after_pass(self, s: Session, c: Candidate, direction: str, parking: str = "") -> None:
        if c.kind == "vehicle" and c.vehicle_id:
            p = s.get(Presence, c.vehicle_id) or Presence(vehicle_id=c.vehicle_id)
            p.state = "inside" if direction == "entry" else "outside"
            p.parking_id = parking
            p.changed_at = utcnow()
            s.add(p)
        elif c.kind == "guest" and c.ref_id:
            gp = s.get(GuestPass, c.ref_id)
            if not gp:
                return
            if gp.kind == "single":
                gp.status = "inside" if direction == "entry" else "used"
                gp.parking_id = parking
            elif direction == "entry" and gp.remaining_uses is not None:
                gp.remaining_uses -= 1
                if gp.remaining_uses <= 0:
                    gp.status = "used"
            s.add(gp)

    def _save_images(self, ev: Event, frame, crop) -> tuple[str | None, str | None]:
        if frame is None and crop is None:
            return None, None
        try:
            import cv2
        except ImportError:  # pragma: no cover
            return None, None
        day = ev.ts.strftime("%Y/%m/%d")
        folder = self.settings.images_dir / day
        folder.mkdir(parents=True, exist_ok=True)
        out: list[str | None] = []
        for img, suffix in ((frame, "full"), (crop, "plate")):
            if img is None:
                out.append(None)
                continue
            rel = Path(day) / f"{ev.id}_{suffix}.jpg"
            ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                (self.settings.images_dir / rel).write_bytes(buf.tobytes())
                out.append(rel.as_posix())
            else:
                out.append(None)
        return out[0], out[1]

    def _save_frames(self, ev: Event, frames: list[dict], motion_ts: float | None) -> list[dict]:
        """Kareleri {olay}_fNN.jpg olarak yazar (saklama süresinde olayın diğer görüntüleriyle silinir).
        t: ilk hareketten (yoksa ilk kareden) geçen sn."""
        day = Path(ev.ts.strftime("%Y/%m/%d"))
        (self.settings.images_dir / day).mkdir(parents=True, exist_ok=True)
        t0 = motion_ts or frames[0]["ts"]
        out = []
        for i, f in enumerate(frames):
            rel = day / f"{ev.id}_f{i:02d}.jpg"
            (self.settings.images_dir / rel).write_bytes(f["jpg"])
            out.append({"path": rel.as_posix(), "t": round(f["ts"] - t0, 2),
                        **{k: f[k] for k in ("text", "conf", "box", "best") if k in f}})
        return out

    def finish_pass(self, event_id: int, opened_ts: float) -> None:
        """Görevli kapıyı olaydan değil canlı ekrandan açtıysa açılış zamanı olaya yazılır (bekleme süresi)."""
        with session_scope() as s:
            ev = s.get(Event, event_id)
            if ev is None or ev.opened_at is not None:
                return
            ev.opened_at = _dt(opened_ts)
            s.add(ev)
            s.commit()
            s.refresh(ev)
        bus.publish("event", event_dict(ev))

    # ---------- kullanıcı eylemleri ----------
    def resolve(self, event_id: int, approve: bool, user: str, user_id: int | None,
                source: str = "queue", true_plate: str | None = None) -> Event:
        with session_scope() as s:
            ev = s.get(Event, event_id)
            if ev is None:
                raise KeyError(event_id)
            gs = self.gates.get(ev.gate_id)
            if approve:
                if gs:
                    res = gs.relay.open(gs.cfg.relay.pulse_ms)
                    ev.relay_ok, ev.opened_at = res.ok, ev.opened_at or utcnow()
                    gs.last_open_ts, gs.last_open_ref = time.time(), (ev.candidate_kind, ev.candidate_ref_id)
                ev.decision = "manual_open"
                if ev.candidate_plate:
                    c = Candidate(ev.candidate_plate, kind=ev.candidate_kind or "vehicle",
                                  ref_id=ev.candidate_ref_id, vehicle_id=ev.vehicle_id)
                    self._after_pass(s, c, ev.direction)
            ev.resolved = True
            ev.decided_by = user
            s.add(ev)
            s.add(Label(event_id=ev.id, vote="yes" if approve else "no", source=source,
                        user_id=user_id, true_plate=normalize(true_plate) if true_plate else
                        (ev.candidate_plate if approve else None),
                        true_vehicle_id=ev.vehicle_id if approve else None))
            s.add(AuditLog(user=user, action="approve" if approve else "reject",
                           target=f"event:{ev.id}", detail={"gate": ev.gate_id}))
            s.commit()
            s.refresh(ev)
        bus.publish("event", event_dict(ev))
        return ev

    def manual_open(self, gate_id: str, user: str, reason: str = "", frame=None) -> Event:
        gs = self.gates[gate_id]
        res = gs.relay.open(gs.cfg.relay.pulse_ms)
        gs.last_open_ts, gs.last_open_ref = time.time(), ("manual", None)
        with session_scope() as s:
            ev = Event(gate_id=gate_id, decision="manual_open", decided_by=user, relay_ok=res.ok,
                       opened_at=utcnow(),
                       note=reason, reasons={"manual": True, "relay": res.detail})
            s.add(ev)
            s.add(AuditLog(user=user, action="manual_open", target=f"gate:{gate_id}",
                           detail={"reason": reason, "ok": res.ok}))
            s.commit()
            s.refresh(ev)
            ev.snapshot_path, _ = self._save_images(ev, frame, None)
            s.add(ev)
            s.commit()
            s.refresh(ev)
        bus.publish("event", event_dict(ev))
        return ev
