"""Türk plaka normalizasyonu ve format doğrulama."""
from __future__ import annotations

import re

# İl kodu 01–81, ardından 1–3 harf, ardından 2–5 rakam
TR_PLATE_RE = re.compile(r"^(0[1-9]|[1-7][0-9]|8[01])([A-Z]{1,3})([0-9]{2,5})$")

_TR_MAP = str.maketrans({"Ç": "C", "Ğ": "G", "İ": "I", "I": "I", "Ö": "O", "Ş": "S", "Ü": "U",
                         "ç": "C", "ğ": "G", "ı": "I", "i": "I", "ö": "O", "ş": "S", "ü": "U"})

UNKNOWN = "?"


def normalize(text: str) -> str:
    """Boşluk/tire/nokta temizler, büyük harfe çevirir, Türkçe karakterleri ASCII'ye indirir.
    '?' bilinmeyen karakter olarak korunur."""
    if not text:
        return ""
    t = text.translate(_TR_MAP).upper()
    return "".join(ch for ch in t if ch.isalnum() or ch == UNKNOWN)


def is_valid_tr(plate: str) -> bool:
    return bool(TR_PLATE_RE.match(normalize(plate)))


def city_code(plate: str) -> str | None:
    p = normalize(plate)
    m = TR_PLATE_RE.match(p)
    if m:
        return m.group(1)
    return p[:2] if len(p) >= 2 and p[:2].isdigit() else None


def pretty(plate: str) -> str:
    """'34ABC123' → '34 ABC 123'"""
    p = normalize(plate)
    m = TR_PLATE_RE.match(p)
    if not m:
        return p
    return f"{m.group(1)} {m.group(2)} {m.group(3)}"
