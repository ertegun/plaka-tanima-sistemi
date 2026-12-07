"""Geçiş klibi ve kapıda bekleme süresi (M1.10).

Alt akıştan (düşük çözünürlük) kısa bir ön-kayıt tamponu tutulur. Hareket başlayınca klip diske yazılmaya
başlar; olay oluşursa (attach) bariyer açılınca + post_s saniye sonra ya da en geç max_s'de kapanır ve
işleyiciye verilir. Olay oluşmazsa (yaya, gölge) hareket bitince silinir.

Video kapalıyken (ya da kodlayıcı yoksa) aynı mantık sadece açılış zamanını yakalamak için çalışır:
şüpheli olayda görevli kapıyı canlı ekrandan açsa bile bekleme süresi olaya yazılır.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import numpy as np

from ..core.config import VideoCfg

log = logging.getLogger(__name__)

# (olay_id, geçici klip yolu ya da None, açılış zamanı ya da None)
DoneFn = Callable[[int, Path | None, float | None], None]


def _shrink(frame: np.ndarray, width: int) -> np.ndarray:
    import cv2

    h, w = frame.shape[:2]
    if w > width:
        h, w = round(h * width / w), width
        frame = cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA)
    # VP8 çift boyut ister
    return frame[: h - h % 2, : w - w % 2]


def _stamp(frame: np.ndarray, ts: float, t0: float) -> np.ndarray:
    """Saat ve hareketin başından geçen süre (bekleme süresini videodan da okuyabilmek için)."""
    import cv2

    f = frame.copy()
    txt = f"{datetime.fromtimestamp(ts):%H:%M:%S}   {ts - t0:+.1f} sn"
    font, scale = cv2.FONT_HERSHEY_SIMPLEX, max(0.5, f.shape[1] / 800)
    (tw, th), base = cv2.getTextSize(txt, font, scale, 1)
    pad = 5
    # Sabit siyah şerit: arka plan ne olursa olsun beyaz yazı okunur (sıkıştırmada da dağılmaz)
    cv2.rectangle(f, (0, 0), (tw + 2 * pad, th + base + 2 * pad), (0, 0, 0), -1)
    cv2.putText(f, txt, (pad, pad + th), font, scale, (255, 255, 255), 1, cv2.LINE_AA)
    return f


class ClipRecorder:
    def __init__(self, reader, cfg: VideoCfg, tmp_dir: Path, name: str,
                 last_open: Callable[[], float | None], on_done: DoneFn) -> None:
        self.reader = reader
        self.cfg = cfg
        self.tmp_dir = tmp_dir
        self.name = name
        self.last_open = last_open
        self.on_done = on_done
        self._pre: deque[tuple[np.ndarray, float]] = deque(maxlen=max(1, round(cfg.pre_s * cfg.fps)))
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._writer = None
        self._path: Path | None = None
        self.start_ts: float | None = None   # bu geçişte ilk hareket
        self.event_id: int | None = None
        self._last: np.ndarray | None = None
        self._tried = False   # bu geçiş için dosya açılmaya çalışıldı mı

    @property
    def active(self) -> bool:
        return self.start_ts is not None

    def start(self) -> ClipRecorder:
        self._thread = threading.Thread(target=self._run, name=f"clip-{self.name}", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        self.cancel()

    # ---------- GateWorker'dan ----------
    def begin(self, motion_ts: float) -> None:
        """Hareket başladı. Kayıt sürüyorsa (ör. şüpheli araç bekliyor) dokunmaz."""
        with self._lock:
            if self.start_ts is not None:
                return
            # Dosya klip iş parçacığında açılır: kodlama kapı hattını (plaka okuma) bekletmesin
            self.start_ts, self.event_id, self._tried = motion_ts, None, False

    def attach(self, event_id: int) -> None:
        """Bu geçiş bir olaya dönüştü: açılışa kadar kayda devam."""
        with self._lock:
            if self.start_ts is not None and self.event_id is None:
                self.event_id = event_id

    def cancel(self) -> None:
        """Olay oluşmadan hareket bitti: klibi sil."""
        with self._lock:
            if self.event_id is None:
                self._reset(delete=True)

    # ---------- iç ----------
    def _open(self, shape) -> None:
        import cv2

        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self._path = self.tmp_dir / f"{self.name}-{int(time.time() * 1000)}.webm"
        w = cv2.VideoWriter(str(self._path), cv2.VideoWriter_fourcc(*"VP80"), self.cfg.fps,
                            (shape[1], shape[0]))
        if not w.isOpened():
            log.warning("[%s] video kodlayıcı açılamadı; sadece süreler kaydedilecek", self.name)
            self._path = None
            return
        self._writer = w

    def _write(self, frame: np.ndarray, ts: float) -> None:
        if self._writer is not None:
            self._writer.write(_stamp(frame, ts, self.start_ts or ts))

    def _reset(self, delete: bool) -> Path | None:
        path = self._path
        if self._writer is not None:
            self._writer.release()
        self._writer, self._path, self.start_ts, self.event_id = None, None, None, None
        if delete and path:
            path.unlink(missing_ok=True)
            return None
        return path

    def _run(self) -> None:
        dt = 1.0 / max(0.5, self.cfg.fps)
        next_t = time.time()
        last_seq = -1
        while not self._stop.is_set():
            next_t += dt
            self._stop.wait(max(0.0, next_t - time.time()))
            if next_t < time.time() - 1:
                next_t = time.time()    # geride kaldıysa yakala (saat ayarı, uyku)
            frame, _, seq = self.reader.latest()
            now = time.time()
            if frame is not None and seq != last_seq:
                last_seq = seq
                if self.cfg.enabled:
                    self._last = _shrink(frame, self.cfg.width)
            done = None
            with self._lock:
                if self.cfg.enabled and self._last is not None:
                    if self.start_ts is None:
                        self._pre.append((self._last, now))
                    elif not self._tried:
                        self._tried = True
                        self._open(self._last.shape)
                        for f, t in self._pre:          # hareketten önceki birkaç saniye
                            if t >= self.start_ts - self.cfg.pre_s:
                                self._write(f, t)
                        self._write(self._last, now)
                    else:
                        # Kare gelmese de son kareyi yaz: video süresi gerçek süreye eşit kalsın
                        self._write(self._last, now)
                if self.start_ts is not None:
                    done = self._check_end(now)
            if done is not None:
                self._finish(*done)

    def _check_end(self, now: float):
        opened = self.last_open()
        opened = opened if opened is not None and opened >= self.start_ts else None
        elapsed = now - self.start_ts
        if self.event_id is None:
            if elapsed > self.cfg.max_s:    # olaysız uzun hareket (ağaç, yağmur): at
                self._reset(delete=True)
            return None
        if opened is not None and now >= opened + self.cfg.post_s or elapsed > self.cfg.max_s:
            eid = self.event_id
            return eid, self._reset(delete=False), opened
        return None

    def _finish(self, event_id: int, path: Path | None, opened: float | None) -> None:
        try:
            self.on_done(event_id, path, opened)
        except Exception:
            log.exception("[%s] klip kaydedilemedi (olay %s)", self.name, event_id)
            if path:
                path.unlink(missing_ok=True)
