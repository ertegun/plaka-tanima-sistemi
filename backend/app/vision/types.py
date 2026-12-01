from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PlateRead:
    """Tek bir karedeki plaka okuması."""
    text: str
    char_confs: list[float]
    det_conf: float = 1.0
    box: tuple[int, int, int, int] | None = None   # x1, y1, x2, y2 (piksel)
    frame_idx: int = 0
    ts: float = 0.0

    @property
    def mean_conf(self) -> float:
        return sum(self.char_confs) / len(self.char_confs) if self.char_confs else 0.0


@dataclass
class VoteResult:
    text: str
    char_confs: list[float]
    consistency: float          # 0..1 — kareler oylanan metinle ne kadar uyumlu
    n_reads: int
    direction: str | None = None  # "approach" | "leave" | None
    best_read: PlateRead | None = None
    alternatives: list[tuple[str, float]] = field(default_factory=list)
