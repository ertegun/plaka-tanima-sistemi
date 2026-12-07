"""Çok kare oylaması (M1.6) ve geçiş yönü tespiti (M1.7).

Aynı araca ait karelerdeki okumalar karakter konumu bazında, OCR güveniyle
ağırlıklandırılmış çoğunluk oyuyla birleştirilir.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from ..matching.matcher import similarity
from ..matching.plate import normalize
from .types import PlateRead, VoteResult


def _weight(r: PlateRead) -> float:
    return max(0.05, r.mean_conf) * max(0.05, r.det_conf)


def vote(reads: list[PlateRead]) -> VoteResult | None:
    reads = [r for r in reads if normalize(r.text)]
    if not reads:
        return None
    for r in reads:
        r.text = normalize(r.text)
        if len(r.char_confs) != len(r.text):
            r.char_confs = [r.mean_conf or 0.5] * len(r.text)

    # 1) Uzunluk seçimi: en yüksek toplam ağırlığa sahip uzunluk
    len_w: dict[int, float] = defaultdict(float)
    for r in reads:
        len_w[len(r.text)] += _weight(r)
    best_len = max(len_w, key=lambda k: len_w[k])
    same_len = [r for r in reads if len(r.text) == best_len]

    # 2) Konum bazında ağırlıklı oy
    chars: list[str] = []
    confs: list[float] = []
    for pos in range(best_len):
        votes: dict[str, float] = defaultdict(float)
        conf_sum: dict[str, float] = defaultdict(float)
        for r in same_len:
            ch = r.text[pos]
            if ch == "?":
                continue
            w = _weight(r) * max(0.05, r.char_confs[pos])
            votes[ch] += w
            conf_sum[ch] += r.char_confs[pos]
        if not votes:
            chars.append("?")
            confs.append(0.0)
            continue
        total = sum(votes.values())
        winner = max(votes, key=lambda k: votes[k])
        n_win = sum(1 for r in same_len if r.text[pos] == winner)
        agreement = votes[winner] / total
        avg_conf = conf_sum[winner] / max(1, n_win)
        chars.append(winner)
        confs.append(round(agreement * avg_conf, 4))

    text = "".join(chars)

    # 3) Tutarlılık: karakter bazında oylanan metinle uyum oranı (tüm okumalar dahil).
    # Farklı uzunluktaki okumalar (kenarı kesik, fazladan karakter) sıfır değil,
    # hizalama benzerliği kadar katkı verir: "34KH9247" ile "34KH924" büyük ölçüde uyumlu.
    agree = 0.0
    for r in reads:
        if len(r.text) == best_len:
            agree += sum(1 for a, b in zip(r.text, text) if a == b) / best_len
        else:
            agree += similarity(r.text, text)[0]
    consistency = agree / len(reads)

    alts = Counter(r.text for r in reads).most_common(4)
    best_read = max(same_len, key=_weight)
    return VoteResult(
        text=text,
        char_confs=confs,
        consistency=round(consistency, 4),
        n_reads=len(reads),
        direction=direction_of(reads),
        best_read=best_read,
        alternatives=[(t, c / len(reads)) for t, c in alts if t != text][:3],
    )


def direction_of(reads: list[PlateRead]) -> str | None:
    """Plaka kutusu büyüyorsa araç kameraya yaklaşıyor (approach), küçülüyorsa uzaklaşıyor (leave)."""
    boxed = sorted((r for r in reads if r.box), key=lambda r: (r.ts, r.frame_idx))
    if len(boxed) < 3:
        return None

    def area(r: PlateRead) -> float:
        x1, y1, x2, y2 = r.box  # type: ignore[misc]
        return max(1, (x2 - x1) * (y2 - y1))

    k = max(1, len(boxed) // 3)
    first = sum(area(r) for r in boxed[:k]) / k
    last = sum(area(r) for r in boxed[-k:]) / k
    ratio = last / first
    if ratio > 1.15:
        return "approach"
    if ratio < 0.87:
        return "leave"
    return None
