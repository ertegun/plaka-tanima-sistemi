"""ROI üzerinde ucuz hareket algılama (M1.2). Düşük çözünürlüklü substream'de çalışır."""
from __future__ import annotations

import numpy as np


def roi_px(shape, roi: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    h, w = shape[:2]
    x1, y1, x2, y2 = roi
    return int(x1 * w), int(y1 * h), int(x2 * w), int(y2 * h)


def in_roi(box: tuple[int, int, int, int] | None, shape, roi: tuple[float, float, float, float]) -> bool:
    """Plaka kutusunun merkezi ROI içinde mi? Kutusu olmayan okuma elenmez."""
    if box is None:
        return True
    x1, y1, x2, y2 = roi_px(shape, roi)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return x1 <= cx <= x2 and y1 <= cy <= y2


class MotionDetector:
    def __init__(self, roi: tuple[float, float, float, float], threshold: float = 0.012,
                 work_width: int = 320) -> None:
        self.roi = roi
        self.threshold = threshold
        self.work_width = work_width
        self._bg: np.ndarray | None = None
        self.last_ratio = 0.0

    def _prep(self, frame: np.ndarray) -> np.ndarray:
        import cv2

        x1, y1, x2, y2 = roi_px(frame.shape, self.roi)
        f = frame[y1:y2, x1:x2]
        scale = self.work_width / max(1, f.shape[1])
        if scale < 1:
            f = cv2.resize(f, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f
        return cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32)

    def update(self, frame: np.ndarray) -> bool:
        """Kareyi işler; ROI'de yeterli değişim varsa True."""
        import cv2

        g = self._prep(frame)
        if self._bg is None or self._bg.shape != g.shape:
            self._bg = g
            return False
        diff = cv2.absdiff(g, self._bg)
        ratio = float((diff > 25).mean())
        self.last_ratio = ratio
        # Yavaş arka plan güncellemesi (ışık değişimine uyum)
        cv2.accumulateWeighted(g, self._bg, 0.05)
        return ratio >= self.threshold
