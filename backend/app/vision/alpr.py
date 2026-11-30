"""ALPR sarmalayıcı: fast-alpr (ONNX) varsa onu, yoksa devre dışı modu kullanır.

Model değişimi (M9.6) için tek nokta burasıdır.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from ..core.config import AlprCfg
from .types import PlateRead

log = logging.getLogger(__name__)


class Recognizer:
    available: bool = False
    name: str = "none"

    def recognize(self, frame: np.ndarray, frame_idx: int = 0, ts: float = 0.0) -> list[PlateRead]:
        return []


class FastAlprRecognizer(Recognizer):
    def __init__(self, cfg: AlprCfg) -> None:
        from fast_alpr import ALPR  # ağır import: sadece gerekince

        kw: dict = {"detector_model": cfg.detector_model, "ocr_model": cfg.ocr_model}
        try:
            self._alpr = ALPR(**kw, detector_providers=cfg.providers, ocr_providers=cfg.providers)
        except TypeError:  # eski fast-alpr sürümleri providers parametresi almıyor
            self._alpr = ALPR(**kw)
        self.available = True
        self.name = f"fast-alpr:{cfg.detector_model}+{cfg.ocr_model}"

    def recognize(self, frame: np.ndarray, frame_idx: int = 0, ts: float = 0.0) -> list[PlateRead]:
        out: list[PlateRead] = []
        for r in self._alpr.predict(frame):
            ocr = getattr(r, "ocr", None)
            det = getattr(r, "detection", None)
            if ocr is None or not getattr(ocr, "text", ""):
                continue
            text = ocr.text.replace("_", "")      # fast-plate-ocr dolgu karakteri
            conf = getattr(ocr, "confidence", 0.5)
            confs = list(conf) if isinstance(conf, (list, tuple, np.ndarray)) else [float(conf)] * len(text)
            confs = [float(c) for c in confs][: len(text)] or [0.5] * len(text)
            box = None
            if det is not None and getattr(det, "bounding_box", None) is not None:
                bb = det.bounding_box
                box = (int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2))
            out.append(PlateRead(text=text, char_confs=confs,
                                 det_conf=float(getattr(det, "confidence", 1.0) or 1.0),
                                 box=box, frame_idx=frame_idx, ts=ts))
        return out


def _pin_model_cache(models_dir: Path) -> None:
    """Model dosyalarını kullanıcı profili yerine data/models altında tutar.
    Windows servisi SYSTEM hesabıyla çalıştığında modeli yeniden (internetten) indirmesin diye."""
    try:
        import fast_plate_ocr.inference.hub as ocr_hub
        import open_image_models.detection.core.hub as det_hub

        det_hub.MODEL_CACHE_DIR = models_dir / "open-image-models"
        ocr_hub.MODEL_CACHE_DIR = models_dir / "fast-plate-ocr"
    except ImportError:  # pragma: no cover
        pass


def make_recognizer(cfg: AlprCfg, models_dir: Path | None = None) -> Recognizer:
    if models_dir is not None:
        _pin_model_cache(models_dir)
    if not cfg.enabled:
        log.warning("ALPR devre dışı (config: alpr.enabled=false)")
        return Recognizer()
    try:
        r = FastAlprRecognizer(cfg)
        log.info("ALPR yüklendi: %s", r.name)
        return r
    except Exception as e:  # noqa: BLE001
        log.error("ALPR yüklenemedi (%s). 'pip install -e .[alpr]' kurulu mu? Kamera okuması "
                  "çalışmayacak; simülasyon ucu kullanılabilir.", e)
        return Recognizer()


def crop(frame: np.ndarray, box: tuple[int, int, int, int] | None, pad: float = 0.15):
    if box is None:
        return None
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = box
    px, py = int((x2 - x1) * pad), int((y2 - y1) * pad)
    x1, y1 = max(0, x1 - px), max(0, y1 - py)
    x2, y2 = min(w, x2 + px), min(h, y2 + py)
    if x2 <= x1 or y2 <= y1:
        return None
    return frame[y1:y2, x1:x2].copy()
