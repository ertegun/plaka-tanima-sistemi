"""Kayıtlı plakalar (kapalı küme) içinde bulanık eşleştirme.

OCR'ın okuduğu metin ile her kayıtlı plaka arasında karıştırma matrisli,
karakter güvenine duyarlı ağırlıklı edit mesafesi hesaplanır.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .confusion import sub_cost
from .plate import normalize

INDEL_COST = 1.0


@dataclass
class Alignment:
    distance: float
    exact_matches: int
    city_ok: bool


@dataclass
class Candidate:
    """Eşleştirme listesindeki bir kayıt (araç veya misafir)."""
    plate: str
    kind: str = "vehicle"           # vehicle | guest
    ref_id: int | None = None       # vehicles.id veya guest_passes.id
    vehicle_id: int | None = None
    t_high_override: float | None = None
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.plate = normalize(self.plate)


@dataclass
class Match:
    candidate: Candidate
    similarity: float               # 0..1
    exact_matches: int
    city_ok: bool


def align(read: str, target: str, confs: list[float] | None = None) -> Alignment:
    """Ağırlıklı Levenshtein + geri izleme ile tam eşleşen karakter sayısı ve il kodu kontrolü.

    confs: okunan her karakter için OCR güveni (0..1). Düşük güvenli bir karakterdeki
    uyuşmazlık daha ucuzdur (OCR zaten emin değildi).
    """
    n, m = len(read), len(target)
    if confs is None or len(confs) != n:
        confs = [1.0] * n
    INF = float("inf")
    d = [[INF] * (m + 1) for _ in range(n + 1)]
    bt: list[list[str]] = [[""] * (m + 1) for _ in range(n + 1)]
    d[0][0] = 0.0
    for i in range(1, n + 1):
        d[i][0] = d[i - 1][0] + INDEL_COST
        bt[i][0] = "D"
    for j in range(1, m + 1):
        d[0][j] = d[0][j - 1] + INDEL_COST
        bt[0][j] = "I"
    for i in range(1, n + 1):
        a = read[i - 1]
        w = 0.5 + 0.5 * max(0.0, min(1.0, confs[i - 1]))
        for j in range(1, m + 1):
            b = target[j - 1]
            c = sub_cost(a, b)
            sub = d[i - 1][j - 1] + (c * w if c > 0 else 0.0)
            dele = d[i - 1][j] + INDEL_COST
            ins = d[i][j - 1] + INDEL_COST
            best = min(sub, dele, ins)
            d[i][j] = best
            bt[i][j] = "S" if best == sub else ("D" if best == dele else "I")

    # Geri izleme: tam eşleşmeler ve hedefin ilk iki karakterine (il kodu) neyin hizalandığı
    i, j = n, m
    exact = 0
    city_pairs: dict[int, str] = {}
    while i > 0 or j > 0:
        op = bt[i][j]
        if op == "S":
            if read[i - 1] == target[j - 1]:
                exact += 1
            if j - 1 < 2:
                city_pairs[j - 1] = read[i - 1]
            i, j = i - 1, j - 1
        elif op == "D":
            i -= 1
        else:
            j -= 1
    city_ok = all(
        k in city_pairs and city_pairs[k] == target[k] for k in range(min(2, m))
    )
    return Alignment(distance=d[n][m], exact_matches=exact, city_ok=city_ok)


def similarity(read: str, target: str, confs: list[float] | None = None) -> tuple[float, Alignment]:
    read, target = normalize(read), normalize(target)
    if not read or not target:
        return 0.0, Alignment(distance=float(max(len(read), len(target))), exact_matches=0, city_ok=False)
    al = align(read, target, confs)
    sim = max(0.0, 1.0 - al.distance / max(len(read), len(target)))
    return sim, al


def rank(read: str, candidates: list[Candidate], confs: list[float] | None = None,
         top_n: int = 5) -> list[Match]:
    """Okunan metni tüm adaylarla karşılaştırır, benzerliğe göre azalan sırada döner.
    Aynı plakanın birden fazla kaydı (araç + misafir) varsa hepsi listelenir."""
    out: list[Match] = []
    for c in candidates:
        sim, al = similarity(read, c.plate, confs)
        out.append(Match(candidate=c, similarity=sim, exact_matches=al.exact_matches,
                         city_ok=al.city_ok))
    out.sort(key=lambda mt: (mt.similarity, mt.exact_matches), reverse=True)
    return out[:top_n]
