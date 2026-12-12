"""Tekrar eden olay bastırma ve net plakada erken karar."""
from app.vision.pipeline import GateWorker
from app.vision.types import PlateRead
from app.vision.voting import vote


def _p(proc, text, conf, dedup=True):
    reads = [PlateRead(text, [conf] * len(text)) for _ in range(3)]
    return proc.process("giris", vote(reads), reads, dedup=dedup)


def test_repeat_suppressed_unless_better_or_opens(client):
    client.post("/api/vehicles", json={"plate": "34ABC123"})
    proc = client.app_ref.state.processor
    first = _p(proc, "35KLM77", 0.6)
    assert first is not None and first.decision != "auto_open"
    assert _p(proc, "35KLM77", 0.6) is None                 # aynı araç, aynı okuma → kayıt yok
    assert _p(proc, "35KLM71", 0.55) is None                # benzer ve skoru düşük okuma da tekrar
    assert _p(proc, "35KLM77", 0.5) is not None             # skoru daha yüksek (0.605 > 0.582) → kaydedilir
    assert _p(proc, "06XYZ99", 0.5) is not None             # farklı araç kaydedilir
    assert _p(proc, "06XYZ99", 0.5, dedup=False) is not None   # simülasyon / görsel yükleme bastırılmaz
    proc.gates["giris"].recent = None
    _p(proc, "35KLM77", 0.6)
    assert _p(proc, "34ABC123", 0.99).decision == "auto_open"   # açacak okuma hiç bastırılmaz


def test_settled():
    r = lambda t, c: PlateRead(t, [c] * len(t))
    assert GateWorker._settled([r("34ABC123", 0.99), r("34ABC123", 0.97)], 2)
    assert not GateWorker._settled([r("34ABC123", 0.99)], 2)
    assert not GateWorker._settled([r("34ABC123", 0.99), r("34ABC12", 0.99)], 2)
    assert not GateWorker._settled([r("34ABC123", 0.99), r("34ABC123", 0.8)], 2)
