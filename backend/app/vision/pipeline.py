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
from .clip import ClipRecorder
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
        self.motion = MotionDetector(cam.roi,cam.motion_threshold)
        st = processor.settings
        self.clip = ClipRecorder(self.sub, st.video, st.data_dir / "tmp", cfg.id,
                                 last_open=self._last_open,
                                 on_done=lambda eid, path, opened: processor.finish_pass(eid, path, opened))
        self._motion_start: float | None = None   # bu geçişte ilk hareket (kapıda bekleme süresi için)
        self._motion_last = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_burst_ts = 0.0
        self.stats = {"bursts": 0, "events": 0, "last_ms": 0.0}

    @property
    def online(self) -> bool:
        return self.sub.online and self.main.online

    def _last_open(self) -> float | None:
        gs = self.proc.gates.get(self.cfg.id)
        return gs.last_open_ts if gs else None

    def start(self) -> None:
        self.clip.start()
        self.sub.start()
        if self.main is not self.sub:
            self.main.start()
        self._thread = threading.Thread(target=self._run, name=f"gate-{self.cfg.id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.clip.stop()
        self.sub.stop()
        if self.main is not self.sub:
            self.main.stop()

    def snapshot(self):
        f, _, _ = self.main.latest()
        return f

    def _run(self) -> None:
        last_seq = -1
        while not self._stop.is_set():
            frame, ts, seq = self.sub.latest()
            gs = self.proc.gates.get(self.cfg.id)
            if gs is not None:
                gs.camera_online = self.online
            if frame is None or seq == last_seq:
                self._stop.wait(0.1)
                continue
            last_seq = seq
            if self.motion.update(frame):
                self._on_motion(ts)
                if self.rec.available:
                    self._burst()
                    self._motion_last = time.time()
            elif self._motion_start is not None and time.time() - self._motion_last > self.QUIET_S:
                self._motion_start = None   # geçiş olaysız bitti (yaya, gölge)
                self.clip.cancel()
            self._stop.wait(0.15)   # substream'i ~6 fps'de kontrol etmek yeterli

    QUIET_S = 3.0   # bu kadar hareketsizlik yeni geçiş sayılır

    def _on_motion(self, ts: float) -> None:
        if self._motion_start is None or ts - self._motion_last > self.QUIET_S:
            self._motion_start = ts
        self._motion_last = ts
        self.clip.begin(self._motion_start)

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
            if self._settled(reads, cam.min_reads):
                break           # net plaka: beklemeden karar ver; bulanıksa kareler zamana yayılarak sürer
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
            ev = self.proc.process(self.cfg.id, v, reads, frame=best_frame, crop=best_crop,
                                   motion_ts=self._motion_start, dedup=True)
            if ev is None:
                self.clip.cancel()
            elif self.clip.active and self.clip.start_ts == self._motion_start:
                self.clip.attach(ev.id)
        except Exception:
            log.exception("[%s] olay işlenemedi", self.cfg.id)
        self._motion_start = None
        # Aynı aracın ikinci kez tetiklemesini önlemek için hareketin sönmesini bekle
        self._settle()

    EARLY_CONF = 0.95   # saha verisinde otomatik açılan okumaların medyan güveni ~0.999

    @classmethod
    def _settled(cls, reads: list[PlateRead], n: int) -> bool:
        """Son n okuma aynı metin ve hepsi yüksek güvenli mi?"""
        last = reads[-n:]
        return len(reads) >= n and len({r.text for r in last}) == 1 \
            and all(r.mean_conf >= cls.EARLY_CONF for r in last)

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
