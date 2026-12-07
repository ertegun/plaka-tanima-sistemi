"""Türk plaka formatına göre okuma düzeltme.

OCR çıktısını TR plaka kalıbına (il kodu 01–81 + 1–3 harf + 2–5 rakam) oturtur:
rakam olması gereken yerdeki harfi benzer rakama (G→6, O→0, S→5 …), harf olması
gereken yerdeki rakamı benzer harfe (8→B, 0→O …) çevirir. TR plakalarda
kullanılmayan Q, W, X harfleri de en yakın geçerli harfe indirilir.

Sadece karıştırma matrisindeki (confusion.py) benzer çiftler kullanılır; benzeri
olmayan bir karakter o kalıbı imkânsız kılar. Birden çok kalıp mümkünse toplam
maliyeti en düşük olan seçilir.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from .confusion import sub_cost
from .plate import UNKNOWN, normalize

DIGITS = "0123456789"
LETTERS = "ABCDEFGHIJKLMNOPRSTUVYZ"        # TR plakada Q, W, X yok
# (harf sayısı, rakam sayısı) — il kodu hariç
LAYOUTS = ((1, 4), (1, 5), (2, 3), (2, 4), (3, 2), (3, 3))
MAX_SWAP_COST = 0.6                       # bundan pahalı karakter değişimi yapılmaz
UNKNOWN_KEEP_COST = 0.5


@dataclass
class Correction:
    text: str                             # TR kalıbına oturtulmuş okuma ('?' kalabilir)
    cost: float                           # güven ağırlıklı toplam değişim maliyeti
    changes: list[tuple[int, str, str]]   # (konum, okunan, düzeltilen)

    @property
    def changed(self) -> bool:
        return bool(self.changes)


def _options(ch: str, allowed: str, conf: float) -> list[tuple[str, float]]:
    """Bu konuma yazılabilecek karakterler ve maliyetleri (ucuzdan pahalıya)."""
    if ch == UNKNOWN:
        return [(UNKNOWN, UNKNOWN_KEEP_COST)]
    w = 0.5 + 0.5 * max(0.0, min(1.0, conf))   # düşük güvenli karakteri değiştirmek ucuz
    out = [(c, 0.0 if c == ch else sub_cost(ch, c) * w) for c in allowed]
    return sorted((o for o in out if o[1] <= MAX_SWAP_COST * w), key=lambda o: o[1])


def _city_ok(a: str, b: str) -> bool:
    if UNKNOWN in (a, b):
        return True
    return 1 <= int(a + b) <= 81


def _fit(text: str, confs: list[float], n_letters: int) -> tuple[str, float] | None:
    classes = "d" * 2 + "l" * n_letters + "d" * (len(text) - 2 - n_letters)
    picked: list[str] = []
    cost = 0.0
    city: list[list[tuple[str, float]]] = []
    for pos, (ch, cls) in enumerate(zip(text, classes)):
        opts = _options(ch, DIGITS if cls == "d" else LETTERS, confs[pos])
        if not opts:
            return None
        if pos < 2:
            city.append(opts)
            continue
        picked.append(opts[0][0])
        cost += opts[0][1]
    best_city = min(((a, b, ca + cb) for (a, ca), (b, cb) in product(*city) if _city_ok(a, b)),
                    key=lambda t: t[2], default=None)
    if best_city is None:
        return None
    return best_city[0] + best_city[1] + "".join(picked), cost + best_city[2]


def correct_tr(text: str, confs: list[float] | None = None) -> Correction | None:
    """Okumayı TR plaka kalıbına oturtur. Uzunluk 7–8 değilse ya da hiçbir kalıba
    benzer karakterlerle oturmuyorsa None döner."""
    t = normalize(text)
    if confs is None or len(confs) != len(t):
        confs = [1.0] * len(t)
    best: tuple[str, float] | None = None
    for n_letters, n_digits in LAYOUTS:
        if 2 + n_letters + n_digits != len(t):
            continue
        r = _fit(t, confs, n_letters)
        if r and (best is None or r[1] < best[1]):
            best = r
    if best is None:
        return None
    fixed, cost = best
    changes = [(i, a, b) for i, (a, b) in enumerate(zip(t, fixed)) if a != b]
    return Correction(text=fixed, cost=round(cost, 4), changes=changes)
