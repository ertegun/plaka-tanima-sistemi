from app.core.config import DecisionCfg, GateCfg
from app.decision.engine import AUTO_OPEN, DENIED, LOGGED, SUSPICIOUS, Context, decide
from app.matching import Candidate
from app.vision.types import VoteResult


def _vote(text, conf=0.95, consistency=0.95):
    return VoteResult(text=text, char_confs=[conf] * len(text), consistency=consistency, n_reads=8)


CANDS = [Candidate("34ABC123", ref_id=1, vehicle_id=1),
         Candidate("06XYZ45", ref_id=2, vehicle_id=2),
         Candidate("34KLM777", ref_id=3, vehicle_id=3)]
GATE = GateCfg(id="g", name="G")


def ctx(**kw):
    return Context(gate=GATE, now=1000.0, **kw)


def test_exact_read_opens():
    d = decide(_vote("34ABC123"), CANDS, DecisionCfg(), ctx())
    assert d.action == AUTO_OPEN
    assert d.candidate.ref_id == 1


def test_one_confusable_char_still_opens():
    d = decide(_vote("34A8C123"), CANDS, DecisionCfg(), ctx())
    assert d.action == AUTO_OPEN


def test_unknown_plate_denied():
    d = decide(_vote("16PQR901"), CANDS, DecisionCfg(), ctx())
    assert d.action == DENIED


def test_bad_read_is_suspicious_not_open():
    d = decide(_vote("3?A?C1?3", conf=0.4, consistency=0.6), CANDS, DecisionCfg(), ctx())
    assert d.action in (SUSPICIOUS, DENIED)
    assert d.action != AUTO_OPEN


def test_r2_margin_blocks_lookalike():
    cands = CANDS + [Candidate("34ABC128", ref_id=9, vehicle_id=9)]
    d = decide(_vote("34ABC12?"), cands, DecisionCfg(), ctx())
    assert d.action == SUSPICIOUS
    assert any(r["rule"] == "R2_margin" for r in d.reasons["rules"])


def test_city_code_required():
    d = decide(_vote("35ABC123"), CANDS, DecisionCfg(), ctx())
    assert d.action != AUTO_OPEN


def test_exit_logs_only():
    d = decide(_vote("34ABC123"), CANDS, DecisionCfg(), ctx(direction="exit"))
    assert d.action == LOGGED
    g = GateCfg(id="g", name="G", open_on_exit=True)
    d2 = decide(_vote("34ABC123"), CANDS, DecisionCfg(), Context(gate=g, now=1.0, direction="exit"))
    assert d2.action == AUTO_OPEN


def test_cooldown_same_vehicle_logged():
    d = decide(_vote("34ABC123"), CANDS, DecisionCfg(),
               ctx(last_open_ts=995.0, last_open_ref=("vehicle", 1)))
    assert d.action == LOGGED


def test_anti_passback_excludes_inside():
    cfg = DecisionCfg(anti_passback=True)
    d = decide(_vote("34ABC123"), CANDS, cfg, ctx(inside={1}))
    assert d.action != AUTO_OPEN


def test_guest_stricter_threshold():
    g = [Candidate("34ABC123", kind="guest", ref_id=5)]
    cfg = DecisionCfg(guest_t_high=0.99)
    d = decide(_vote("34A8C123"), g, cfg, ctx())
    assert d.action == SUSPICIOUS


def test_vehicle_override():
    c = [Candidate("34ABC123", ref_id=1, vehicle_id=1, t_high_override=0.999)]
    d = decide(_vote("34A8C123"), c, DecisionCfg(), ctx())
    assert d.action == SUSPICIOUS


def test_neighbor_plate_does_not_block_clean_read():
    # Tek karakter farklı komşu plaka varken net okuma (güven 0.9) yine açmalı
    cands = CANDS + [Candidate("34ABC128", ref_id=9, vehicle_id=9)]
    d = decide(_vote("34ABC123", conf=0.9), cands, DecisionCfg(), ctx())
    assert d.action == AUTO_OPEN


def test_blacklist_never_opens_and_wins_over_vehicle():
    bl = [Candidate("34ABC123", kind="blacklist", ref_id=7, meta={"note": "borç"})]
    d = decide(_vote("34ABC123"), CANDS + bl, DecisionCfg(), ctx())
    assert d.action == DENIED and d.candidate.kind == "blacklist"
    rule = next(r for r in d.reasons["rules"] if r["rule"] == "blacklist")
    assert rule["alarm"] and rule["note"] == "borç"


def test_blacklist_lookalike_of_resident_goes_to_guard():
    bl = [Candidate("34ABC128", kind="blacklist", ref_id=7)]
    d = decide(_vote("34ABC12?"), CANDS + bl, DecisionCfg(), ctx())
    assert d.action in (SUSPICIOUS, DENIED) and d.action != AUTO_OPEN


def test_wrong_way_blocks_only_when_enabled():
    leaving = VoteResult(text="34ABC123", char_confs=[0.95] * 8, consistency=0.95, n_reads=8, direction="leave")
    assert decide(leaving, CANDS, DecisionCfg(), ctx()).action == AUTO_OPEN
    gate = GateCfg(id="g", name="G", block_wrong_way=True)
    d = decide(leaving, CANDS, DecisionCfg(), Context(gate=gate, now=1000.0))
    assert d.action == LOGGED and {"rule": "wrong_way"} in d.reasons["rules"]
    approaching = VoteResult(text="34ABC123", char_confs=[0.95] * 8, consistency=0.95, n_reads=8, direction="approach")
    assert decide(approaching, CANDS, DecisionCfg(), Context(gate=gate, now=1000.0)).action == AUTO_OPEN
