"""ROI üzerinde ucuz hareket algılama (M1.2). Düşük çözünürlüklü substream'de çalışır.

ROI bir çokgendir: köşe noktaları kare boyutuna oranla (0–1) verilir.
"""
from __future__ import annotations

from collections.abc import Sequence

import numpy as np

Roi = Sequence[tuple[float, float]]


def roi_px(shape, roi: Roi) -> np.ndarray:
    """Çokgen köşelerini piksele çevirir (kare içine kırpılmış, int32 Nx2)."""
    h, w = shape[:2]
    pts = np.array(roi, dtype=np.float64) * (w, h)
    return np.clip(pts, 0, (w - 1, h - 1)).astype(np.int32)


def in_roi(box: tuple[int, int, int, int] | None, shape, roi: Roi) -> bool:
    """Plaka kutusunun merkezi ROI çokgeni içinde (veya kenarında) mı? Kutusu olmayan okuma elenmez."""
    if box is None:
        return True
    import cv2

    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return cv2.pointPolygonTest(roi_px(shape, roi), (float(cx), float(cy)), False) >= 0


class MotionDetector:
    def __init__(self, roi: Roi, threshold: float = 0.012, work_width: int = 320) -> None:
        self.roi = roi
        self.threshold = threshold
        self.work_width = work_width
        self._bg: np.ndarray | None = None
        self._geom: tuple | None = None   # (kare boyutu, kırpma dikdörtgeni, çalışma boyutu, maske)
        self.last_ratio = 0.0

    def _geometry(self, shape) -> tuple:
        import cv2

        if self._geom is None or self._geom[0] != shape[:2]:
            pts = roi_px(shape, self.roi)
            x, y, w, h = cv2.boundingRect(pts)
            mask = np.zeros((h, w), np.uint8)
            cv2.fillPoly(mask, [pts - (x, y)], 1)
            tw = min(w, self.work_width)
            size = (tw, max(1, round(h * tw / max(1, w))))
            if size != (w, h):
                mask = cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST)
            self._geom = (shape[:2], (x, y, w, h), size, mask.astype(bool))
        return self._geom

    def _prep(self, frame: np.ndarray) -> np.ndarray:
        import cv2

        _, (x, y, w, h), size, _ = self._geometry(frame.shape)
        f = frame[y:y + h, x:x + w]
        if size != (f.shape[1], f.shape[0]):
            f = cv2.resize(f, size, interpolation=cv2.INTER_AREA)
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f
        return cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32)

    def update(self, frame: np.ndarray) -> bool:
        """Kareyi işler; ROI çokgeninde yeterli değişim varsa True."""
        import cv2

        g = self._prep(frame)
        if self._bg is None or self._bg.shape != g.shape:
            self._bg = g
            return False
        diff = cv2.absdiff(g, self._bg)
        mask = self._geom[3]
        # Sadece çokgen içindeki pikseller sayılır (dışarıdaki ataç yeri, yol vb. etkilemez)
        ratio = float((diff[mask] > 25).mean()) if mask.any() else 0.0
        self.last_ratio = ratio
        # Yavaş arka plan güncellemesi (ışık değişimine uyum)
        cv2.accumulateWeighted(g, self._bg, 0.05)
        return ratio >= self.threshold
