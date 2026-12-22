"""RTSP okuyucu (M1.1): arka planda en son kareyi tutar, koparsa yeniden bağlanır.

Tampon birikmesin diye sürekli okur ve sadece son kareyi saklar.
"""
from __future__ import annotations

import logging
import os
import threading
import time

import numpy as np

log = logging.getLogger(__name__)

# RTSP'yi TCP üzerinden zorla (UDP paket kaybı görüntü bozulmasına yol açar)
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")

# DirectShow aynı USB kamerayı iki iş parçacığından aynı anda açıp kapatınca C++ istisnası atıp
# süreci sessizce çökertebiliyor (iki kapı aynı "0" kamerası): yerel cihaz açma/kapama sırayla yapılır.
_DEVICE_LOCK = threading.Lock()


def open_capture(url: str):
    """RTSP/dosya için FFmpeg, "0" gibi sayı için USB/webcam açar."""
    import cv2

    if not url.isdigit():
        return cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    with _DEVICE_LOCK:
        return cv2.VideoCapture(int(url))


def close_capture(cap, url: str) -> None:
    if not url.isdigit():
        cap.release()
        return
    with _DEVICE_LOCK:
        cap.release()


class StreamReader:
    def __init__(self, url: str, name: str = "") -> None:
        self.url = url
        self.name = name or url
        self._frame: np.ndarray | None = None
        self._ts = 0.0
        self._seq = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.online = False

    def start(self) -> StreamReader:
        self._thread = threading.Thread(target=self._run, name=f"cap-{self.name}", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def latest(self) -> tuple[np.ndarray | None, float, int]:
        with self._lock:
            return self._frame, self._ts, self._seq

    def _open(self):
        import cv2

        cap = open_capture(self.url)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _run(self) -> None:
        import cv2

        backoff = 1.0
        while not self._stop.is_set():
            cap = self._open()
            if not cap.isOpened():
                self.online = False
                log.warning("[%s] kamera açılamadı, %.0fs sonra tekrar", self.name, backoff)
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 5)   # kopan kamerayı en geç 5 sn'de bir yeniden dene
                continue
            log.info("[%s] kamera bağlandı", self.name)
            self.online, backoff, fails = True, 1.0, 0
            # Kayıtlı video dosyası ise gerçek zamanlı hızda oynat (saha kayıtlarıyla test için)
            is_file = "://" not in self.url and not self.url.isdigit()
            frame_dt = 1.0 / (cap.get(cv2.CAP_PROP_FPS) or 15) if is_file else 0.0
            next_t = time.time()
            while not self._stop.is_set():
                if frame_dt:
                    next_t += frame_dt
                    time.sleep(max(0.0, next_t - time.time()))
                ok, frame = cap.read()
                if not ok or frame is None:
                    if is_file:
                        break       # video bitti: baştan oynat
                    fails += 1
                    if fails > 25:
                        break
                    time.sleep(0.04)
                    continue
                fails = 0
                with self._lock:
                    self._frame, self._ts = frame, time.time()
                    self._seq += 1
            close_capture(cap, self.url)
            self.online = False
            log.warning("[%s] akış koptu, yeniden bağlanılıyor", self.name)
