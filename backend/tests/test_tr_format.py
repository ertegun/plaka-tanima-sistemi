"""Sahadan gelen gerçek okuma hataları (2026-12-06/07)."""
from app.core.config import DecisionCfg, GateCfg
from app.decision.engine import AUTO_OPEN, SUSPICIOUS, Context, decide
from app.matching import Candidate, similarity
from app.matching.matcher import align
from app.matching.tr_format import correct_tr
from app.vision.types import PlateRead, VoteResult
from app.vision.voting import vote


def test_letters_in_city_code_become_digits():
    c = correct_tr("GASA349")
    assert c.text == "64SA349"
    assert [(i, a, b) for i, a, b in c.changes] == [(0, "G", "6"), (1, "A", "4")]


def test_digit_in_letter_zone_becomes_letter():
    assert correct_tr("34A8C123").text == "34ABC123"
    assert correct_tr("O6ABC12").text == "06ABC12"


def test_valid_plate_untouched_and_impossible_is_none():
    assert not correct_tr("34KH9247").changed
    assert correct_tr("ABCDEFG") is None
    assert correct_tr("ZL278") is None          # 5 karakter: hiçbir kalıba oturmaz


def test_no_q_w_x_in_tr_plates():
    assert correct_tr("34QW123").text == "34OM123"


def test_missing_last_char_is_cheap():
    # 34KH924 → 34KH9247: kenardaki eksik karakter yarı maliyet
    sim, al = similarity("34KH924", "34KH9247")
    assert sim > 0.93 and al.city_ok


def test_city_code_allows_one_lookalike():
    assert align("77ADA919", "72ADA919").city_ok          # 7↔2 benzer
    assert not align("35ABC123", "34ABC123").city_ok      # 5↔4 benzer değil
    assert not align("3?ABC123", "34ABC123").city_ok      # okunamayan il kodu sayılmaz
    al = align("3?ABC123", "34ABC123")
    assert not al.city_missing                            # '?' eksik değil, tanınmamış


def test_truncated_city_is_missing_not_mismatch():
    al = align("ZL278", "34BZL278")
    assert not al.city_ok and al.city_missing
    al = align("35BZL278", "34BZL278")
    assert not al.city_ok and not al.city_missing


def test_truncated_reads_still_count_for_consistency():
    reads = [PlateRead(text=t, char_confs=[0.9] * len(t)) for t in
             ("34KH924", "34KH924", "34KH924", "34KH9247", "34KH9247")]
    assert vote(reads).consistency > 0.9


def _decide(text, cands, cons=0.6):
    v = VoteResult(text=text, char_confs=[0.8] * len(text), consistency=cons, n_reads=8)
    return decide(v, cands, DecisionCfg(), Context(gate=GateCfg(id="g", name="g"), now=0))


CANDS = [Candidate("34HSY049", ref_id=1), Candidate("34KH9247", ref_id=2),
         Candidate("72ADA919", ref_id=3), Candidate("34BZL278", ref_id=4)]


def test_field_cases():
    assert _decide("34KH924", CANDS).action == AUTO_OPEN
    assert _decide("77ADA919", CANDS).action == AUTO_OPEN
    # Sol taraf parlamada kayıp: il kodu okunmadı → engel değil, tutarlı okunduysa açar
    d = _decide("ZL278", CANDS, cons=0.95)
    assert d.action == AUTO_OPEN and d.candidate.ref_id == 4
    assert {"rule": "R1_city_code_unread"} in d.reasons["rules"]
    assert _decide("ZL278", CANDS, cons=0.5).action == SUSPICIOUS   # tutarsızsa yine kuyruk
    # İl kodu okunmuş ve farklı → başka araç olabilir, açmaz
    for other in ("35BZL278", "06BZL278"):
        assert _decide(other, CANDS, cons=0.95).action == SUSPICIOUS
    d = _decide("GASA349", CANDS)
    assert d.reasons["read_tr"] == "64SA349" and d.action != AUTO_OPEN
