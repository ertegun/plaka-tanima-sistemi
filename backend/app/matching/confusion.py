"""OCR karakter karıştırma matrisi.

Görsel olarak benzeyen karakter çiftleri için düşük ikame maliyeti tanımlar.
İleride (M9.7) etiketli veriden otomatik güncellenecek; şimdilik elle tanımlı.
"""
from __future__ import annotations

# (a, b): maliyet  — 0 = aynı, 1 = tamamen farklı
_PAIRS: dict[tuple[str, str], float] = {}


def _add(group: str, cost: float) -> None:
    for a in group:
        for b in group:
            if a != b:
                key = (a, b)
                _PAIRS[key] = min(_PAIRS.get(key, 1.0), cost)


# Çok sık karışanlar
for g in ("0OD", "0Q", "OQ", "8B", "1I", "1L", "IL", "5S", "2Z", "6G", "UV", "MN", "KX", "4A",
          "7T", "17", "3B", "CG", "EF", "HN", "PR", "WM", "YV"):
    _add(g, 0.35)
# Daha az sık
for g in ("6B", "9G", "3E", "8S", "1T", "1J", "DB", "PF", "RK", "UO", "8O", "9D", "27"):
    _add(g, 0.6)

UNKNOWN_COST = 0.5  # '?' ile herhangi bir karakter


def sub_cost(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if a == "?" or b == "?":
        return UNKNOWN_COST
    return _PAIRS.get((a, b), 1.0)


def confusable(a: str, b: str, max_cost: float = 0.4) -> bool:
    return sub_cost(a, b) <= max_cost


def update_pair(a: str, b: str, cost: float) -> None:
    """Veriyle öğrenilen maliyeti uygular (iki yönlü)."""
    cost = max(0.05, min(1.0, cost))
    _PAIRS[(a, b)] = cost
    _PAIRS[(b, a)] = cost
