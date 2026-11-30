from app.vision.types import PlateRead
from app.vision.voting import vote


def _r(text, conf=0.9, box=None, i=0):
    return PlateRead(text=text, char_confs=[conf] * len(text), box=box, frame_idx=i)


def test_majority_per_position():
    reads = [_r("34ABC123"), _r("34A8C123"), _r("34ABC1Z3"), _r("34ABC123"), _r("3AABC123", 0.5)]
    v = vote(reads)
    assert v.text == "34ABC123"
    assert 0.8 < v.consistency <= 1.0
    assert v.n_reads == 5


def test_length_choice_ignores_outlier_length():
    reads = [_r("34ABC123"), _r("34ABC123"), _r("34ABC12", 0.6)]
    assert vote(reads).text == "34ABC123"


def test_empty():
    assert vote([]) is None
    assert vote([_r("")]) is None


def test_direction():
    reads = [_r("34ABC123", box=(0, 0, 10 + i * 5, 5 + i * 2), i=i) for i in range(6)]
    assert vote(reads).direction == "approach"
    reads = [_r("34ABC123", box=(0, 0, 40 - i * 5, 20 - i * 2), i=i) for i in range(6)]
    assert vote(reads).direction == "leave"
