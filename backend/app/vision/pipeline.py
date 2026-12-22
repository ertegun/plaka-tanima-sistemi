"""Kapı başına görüntü hattı (M1): substream hareket → mainstream burst → ALPR → oylama → işleyici.

Model sadece hareket olduğunda çalışır; boşta CPU kullanımı çok düşüktür.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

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
        self.motion = MotionDetector(cam.roi,cam.motion_threshold)
        self._motion_start: float | None = None   # bu geçişte ilk hareket (kapıda bekleme süresi için)
        self._motion_last = 0.0
        # Bu geçişte modele verilen kareler (olay detayında peş peşe oynatılır, M1.10)
        self._frames: deque[dict] = deque(maxlen=self.FRAMES_MAX)
        self._pending: tuple[int, float] | None = None   # (olay, ilk hareket): görevlinin açması bekleniyor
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
            frame, ts, seq = self.sub.latest()
            gs = self.proc.gates.get(self.cfg.id)
            if gs is not None:
                gs.camera_online = self.online
            self._check_open()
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
                self._frames.clear()
            self._stop.wait(0.15)   # substream'i ~6 fps'de kontrol etmek yeterli

    QUIET_S = 3.0   # bu kadar hareketsizlik yeni geçiş sayılır
    FRAMES_MAX = 60  # uzun geçişte sadece son kareler kalır (bellek/disk sınırı)
    FRAME_W = 640    # saklanan kare genişliği (px)
    OPEN_WAIT_S = 90.0  # şüpheli olayda görevlinin açmasını en fazla bu kadar bekle (bekleme süresi için)

    def _on_motion(self, ts: float) -> None:
        if self._motion_start is None or ts - self._motion_last > self.QUIET_S:
            self._motion_start = ts
            self._frames.clear()
        self._motion_last = ts

    def _check_open(self) -> None:
        """Şüpheli olayda görevli kapıyı canlı ekrandan açsa bile bekleme süresi olaya yazılsın."""
        if self._pending is None:
            return
        eid, t0 = self._pending
        opened = self._last_open()
        if opened is not None and opened >= t0:
            self._pending = None
            self.proc.finish_pass(eid, opened)
        elif time.time() - t0 > self.OPEN_WAIT_S:
            self._pending = None

    def _keep_frame(self, frame, ts: float, read: PlateRead | None) -> dict | None:
        f = keep_frame(frame, ts, read, self.FRAME_W)
        if f:
            self._frames.append(f)
        return f

    def _burst(self) -> None:
        cam = self.cfg.camera
        t0 = time.perf_counter()
        reads: list[PlateRead] = []
        best_frame, best_crop, best_w, best_f = None, None, -1.0, None
        last_seq = -1
        misses = 0
        # İki yönlü kapıda yön plaka kutusunun büyüyüp küçülmesinden bulunur (direction_of en az 3 kare ister)
        need = max(cam.min_reads, 3) if self.cfg.direction == "both" else cam.min_reads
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
            kept = self._keep_frame(frame, ts, rs[0] if rs else None)
            if not rs:
                misses += 1
                if misses >= 6 and not reads:
                    break       # plaka yok (yaya, gölge vb.)
            for r in rs[:1]:    # kapı başına tek araç varsayımı: en güvenli okuma
                reads.append(r)
                w = r.mean_conf * r.det_conf
                if w > best_w:
                    best_w, best_frame, best_crop = w, frame, crop(frame, r.box)
                    best_f = kept
            if self._settled(reads, need):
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
        if best_f is not None:
            best_f["best"] = True   # kararı belirleyen kare (fotoğrafı ve kırpması kaydedilen)
        frames = list(self._frames)
        try:
            ev = self.proc.process(self.cfg.id, v, reads, frame=best_frame, crop=best_crop,
                                   motion_ts=self._motion_start, dedup=True, frames=frames)
            if ev is not None and ev.opened_at is None and self._motion_start and self._pending is None:
                self._pending = (ev.id, self._motion_start)
        except Exception:
            log.exception("[%s] olay işlenemedi", self.cfg.id)
        self._motion_start = None
        self._frames.clear()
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


def keep_frame(frame, ts: float, read: PlateRead | None, width: int) -> dict | None:
    """Kareyi küçültüp JPEG'e çevirir (bellekte ham kare tutulmasın); plaka kutusu 0..1 oranıyla."""
    import cv2

    h, w = frame.shape[:2]
    small = cv2.resize(frame, (width, round(h * width / w)), interpolation=cv2.INTER_AREA) if w > width else frame
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    if not ok:
        return None
    f: dict = {"jpg": buf.tobytes(), "ts": ts}
    if read is not None:
        f.update(text=read.text, conf=round(read.mean_conf, 3))
        if read.box:
            x1, y1, x2, y2 = read.box
            f["box"] = [round(x1 / w, 4), round(y1 / h, 4), round(x2 / w, 4), round(y2 / h, 4)]
    return f
