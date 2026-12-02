"""Kapı başına görüntü hattı (M1): substream hareket → mainstream burst → ALPR → oylama → işleyici.

Model sadece hareket olduğunda çalışır; boşta CPU kullanımı çok düşüktür.
"""
from __future__ import annotations

import logging
import threading
import time

from ..core.config import GateCfg
from ..services.processor import Processor
from .alpr import Recognizer, crop
from .capture import StreamReader
from .motion import MotionDetector, in_roi
from .types import PlateRead
from .voting import vote

log = logging.getLogger(__name__)


class GateWorker:
    def __init__(self, cfg: GateCfg, recognizer: Recognizer, processor: Processor) -> None:
        self.cfg = cfg
        self.rec = recognizer
        self.proc = processor
        cam = cfg.camera
        self.sub = StreamReader(cam.sub_url or cam.main_url, f"{cfg.id}-sub")
        # Tek URL varsa aynı kamera iki kez açılmasın (webcam kilitlenir, RTSP bağlantı limiti dolar)
        self.main = self.sub if cam.main_url in ("", self.sub.url) \
            else StreamReader(cam.main_url, f"{cfg.id}-main")
        self.motion = MotionDetector(tuple(cam.roi), cam.motion_threshold)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_burst_ts = 0.0
        self.stats = {"bursts": 0, "events": 0, "last_ms": 0.0}

    @property
    def online(self) -> bool:
        return self.sub.online and self.main.online

    def start(self) -> None:
        self.sub.start()
        if self.main is not self.sub:
            self.main.start()
        self._thread = threading.Thread(target=self._run, name=f"gate-{self.cfg.id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.sub.stop()
        if self.main is not self.sub:
            self.main.stop()

    def snapshot(self):
        f, _, _ = self.main.latest()
        return f

    def _run(self) -> None:
        last_seq = -1
        while not self._stop.is_set():
            frame, _, seq = self.sub.latest()
            gs = self.proc.gates.get(self.cfg.id)
            if gs is not None:
                gs.camera_online = self.online
            if frame is None or seq == last_seq:
                self._stop.wait(0.1)
                continue
            last_seq = seq
            if self.motion.update(frame) and self.rec.available:
                self._burst()
            self._stop.wait(0.15)   # substream'i ~6 fps'de kontrol etmek yeterli

    def _burst(self) -> None:
        cam = self.cfg.camera
        t0 = time.perf_counter()
        reads: list[PlateRead] = []
        best_frame, best_crop, best_w = None, None, -1.0
        last_seq = -1
        misses = 0
        for i in range(cam.burst_frames * 2):
            if len(reads) >= cam.burst_frames or self._stop.is_set():
                break
            frame, ts, seq = self.main.latest()
            if frame is None or seq == last_seq:
                time.sleep(0.03)
                continue
            last_seq = seq
            # ROI dışındaki plakalar (park halindeki araçlar vb.) atılır
            rs = [r for r in self.rec.recognize(frame, frame_idx=i, ts=ts)
                  if in_roi(r.box, frame.shape, cam.roi)]
            if not rs:
                misses += 1
                if misses >= 6 and not reads:
                    break       # plaka yok (yaya, gölge vb.)
            for r in rs[:1]:    # kapı başına tek araç varsayımı: en güvenli okuma
                reads.append(r)
                w = r.mean_conf * r.det_conf
                if w > best_w:
                    best_w, best_frame, best_crop = w, frame, crop(frame, r.box)
            time.sleep(cam.burst_interval_s)
        self.stats["bursts"] += 1
        if len(reads) < cam.min_reads:
            return
        v = vote(reads)
        if v is None:
            return
        self.stats["last_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        self.stats["events"] += 1
        try:
            self.proc.process(self.cfg.id, v, reads, frame=best_frame, crop=best_crop)
        except Exception:
            log.exception("[%s] olay işlenemedi", self.cfg.id)
        # Aynı aracın ikinci kez tetiklemesini önlemek için hareketin sönmesini bekle
        self._settle()

    def _settle(self, max_s: float = 6.0) -> None:
        end = time.time() + max_s
        quiet = 0
        while time.time() < end and not self._stop.is_set():
            frame, _, _ = self.sub.latest()
            if frame is not None and not self.motion.update(frame):
                quiet += 1
                if quiet >= 5:
                    return
            else:
                quiet = 0
            time.sleep(0.15)
