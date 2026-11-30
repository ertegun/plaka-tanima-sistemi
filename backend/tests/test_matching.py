from app.matching import Candidate, is_valid_tr, normalize, pretty, rank, similarity
from app.matching.matcher import align


def test_normalize():
    assert normalize("34 abc-123") == "34ABC123"
    assert normalize("06 ŞİĞ 45") == "06SIG45"
    assert normalize("34 A? 12") == "34A?12"


def test_tr_format():
    assert is_valid_tr("34 ABC 123")
    assert is_valid_tr("06 A 1234")
    assert is_valid_tr("81 AB 123")
    assert not is_valid_tr("82 AB 123")
    assert not is_valid_tr("00 AB 123")
    assert not is_valid_tr("34 1234")
    assert pretty("34abc123") == "34 ABC 123"


def test_exact_match_is_one():
    sim, al = similarity("34ABC123", "34ABC123")
    assert sim == 1.0
    assert al.exact_matches == 8
    assert al.city_ok


def test_confusable_beats_random():
    # 8↔B karışıklığı, rastgele bir karakter hatasından daha ucuz olmalı
    s_conf, _ = similarity("34A8C123", "34ABC123")
    s_rand, _ = similarity("34AXC123", "34ABC123")
    assert s_conf > s_rand
    assert s_conf > 0.9


def test_low_confidence_char_is_cheaper():
    hi, _ = similarity("34AXC123", "34ABC123", [1.0] * 8)
    lo_confs = [1.0] * 8
    lo_confs[3] = 0.1
    lo, _ = similarity("34AXC123", "34ABC123", lo_confs)
    assert lo > hi


def test_missing_char_and_unknown():
    s1, al1 = similarity("34ABC12", "34ABC123")   # son karakter kaçmış
    assert s1 > 0.85 and al1.city_ok
    s2, _ = similarity("34AB?123", "34ABC123")
    assert s2 > 0.9


def test_city_code_check():
    al = align("35ABC123", "34ABC123")
    assert not al.city_ok


def test_rank_picks_right_candidate():
    cands = [Candidate("34 ABC 123", ref_id=1), Candidate("34 ABD 128", ref_id=2),
             Candidate("06 XYZ 99", ref_id=3)]
    res = rank("34A8C1Z3", cands)
    assert res[0].candidate.ref_id == 1
    assert res[0].similarity > res[1].similarity


def test_close_candidates_have_small_margin():
    cands = [Candidate("34ABC123", ref_id=1), Candidate("34ABC128", ref_id=2)]
    res = rank("34ABC12?", cands)
    assert abs(res[0].similarity - res[1].similarity) < 0.05
