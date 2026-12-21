"""Röle istemcisi (M4.3–M4.5). ESP8266/ESP32 firmware'i ile HTTP üzerinden konuşur.
Driver gerekmez; Windows'ta ve Docker'da aynı çalışır."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from ..core.config import RelayCfg

log = logging.getLogger(__name__)


@dataclass
class RelayResult:
    ok: bool
    detail: str = ""
    latency_ms: float = 0.0


class BaseRelay:
    online: bool = False
    last_status: dict | None = None

    def open(self, pulse_ms: int | None = None) -> RelayResult:  # pragma: no cover
        raise NotImplementedError

    def status(self) -> dict | None:  # pragma: no cover
        raise NotImplementedError


class MockRelay(BaseRelay):
    """Geliştirme/test için sahte röle. Açma çağrılarını kaydeder."""

    def __init__(self) -> None:
        self.calls: list[tuple[float, int]] = []
        self.online = True

    def open(self, pulse_ms: int | None = None) -> RelayResult:
        self.calls.append((time.time(), pulse_ms or 0))
        log.info("MOCK röle: bariyer açıldı (%s ms)", pulse_ms)
        return RelayResult(ok=True, detail="mock")

    def status(self) -> dict:
        self.last_status = {"mock": True, "opens": len(self.calls)}
        return self.last_status


class EspRelay(BaseRelay):
    def __init__(self, cfg: RelayCfg) -> None:
        self.cfg = cfg
        self.base = cfg.url.rstrip("/")

    def _headers(self) -> dict:
        return {"X-Token": self.cfg.token}

    def open(self, pulse_ms: int | None = None) -> RelayResult:
        pulse = pulse_ms or self.cfg.pulse_ms
        last_err = ""
        for attempt in range(2):            # 1 yeniden deneme
            t0 = time.perf_counter()
            try:
                r = httpx.post(f"{self.base}/open", params={"ms": pulse}, headers=self._headers(),
                               timeout=self.cfg.timeout_s)
                dt = (time.perf_counter() - t0) * 1000
                if r.status_code == 200:
                    self.online = True
                    return RelayResult(ok=True, detail=r.text[:200], latency_ms=round(dt, 1))
                last_err = f"HTTP {r.status_code}: {r.text[:200]}"
                if r.status_code in (401, 403):
                    break                   # token hatası: tekrar denemenin anlamı yok
            except httpx.HTTPError as e:
                last_err = f"{type(e).__name__}: {e}"
            log.warning("Röle açma denemesi %d başarısız: %s", attempt + 1, last_err)
        self.online = False
        return RelayResult(ok=False, detail=last_err)

    def status(self) -> dict | None:
        try:
            r = httpx.get(f"{self.base}/status", headers=self._headers(), timeout=self.cfg.timeout_s)
            r.raise_for_status()
            self.online = True
            self.last_status = r.json()
        except (httpx.HTTPError, ValueError) as e:
            self.online = False
            self.last_status = {"error": str(e)}
        return self.last_status


class HidRelay(BaseRelay):
    """dcttech "USBRelayN" HID röle (16C0:05DF, sürücüsüz). Adres: "usb-hid" veya "usb-hid:<kanal>"."""
    VID, PID = 0x16C0, 0x05DF

    def __init__(self, cfg: RelayCfg, channel: int) -> None:
        self.cfg = cfg
        self.channel = channel
        try:
            self._set(False)                # açılışta güvenli durum: röle bırakılmış
        except (OSError, ValueError) as e:
            log.error("USB HID röle bulunamadı: %s", e)

    def _dev(self):
        import hid  # opsiyonel bağımlılık (hidapi)
        d = hid.device()
        d.open(self.VID, self.PID)          # her çağrıda aç: cihaz çıkarılıp takılırsa da çalışsın
        return d

    def _set(self, on: bool) -> None:
        d = self._dev()
        try:
            d.send_feature_report([0, 0xFF if on else 0xFD, self.channel, 0, 0, 0, 0, 0, 0])
        finally:
            d.close()
        self.online = True

    def open(self, pulse_ms: int | None = None) -> RelayResult:
        pulse = min(pulse_ms or self.cfg.pulse_ms, 3000)
        t0 = time.perf_counter()
        try:
            self._set(True)
            try:
                time.sleep(pulse / 1000)
            finally:
                self._set(False)
        except (OSError, ValueError, ImportError) as e:
            self.online = False
            try:
                self._set(False)            # yarıda kaldıysa röleyi bırakmayı bir kez daha dene
            except (OSError, ValueError, ImportError):
                pass
            return RelayResult(ok=False, detail=f"USB HID röle: {e}")
        return RelayResult(ok=True, detail=f"usb-hid kanal {self.channel}",
                           latency_ms=round((time.perf_counter() - t0) * 1000, 1))

    def status(self) -> dict | None:
        try:
            d = self._dev()
            try:
                r = d.get_feature_report(0, 9)  # [id, seri(5), -, -, kanal bit maskesi]
                product = d.get_product_string()
            finally:
                d.close()
            self.online = True
            self.last_status = {"device": product, "serial": bytes(r[1:6]).decode(errors="replace"),
                                "channel": self.channel, "on": bool(r[8] >> (self.channel - 1) & 1)}
        except (OSError, ValueError, ImportError) as e:
            self.online = False
            self.last_status = {"error": f"USB HID röle takılı değil: {e}"}
        return self.last_status


class SerialRelay(BaseRelay):
    """MasterPTS'in RS232 röle kutusu ("V1" kart, 3 röle). Adres: "rs232:<port>:<kanal>", ör. rs232:COM3:1.
    Protokol MasterPTS'ten çözüldü (NsIODriver.OpenTheV1Door): 9600 8N1, kanal numarası tek ASCII
    karakter ("1"–"3"). Kart cevap vermez; darbe süresini kart kendisi belirler (pulse_ms kullanılmaz)."""

    def __init__(self, cfg: RelayCfg) -> None:
        self.cfg = cfg
        port, _, ch = cfg.url.strip()[len("rs232:"):].rpartition(":")
        self.port, self.channel = port, int(ch)

    def _write(self, data: bytes) -> None:
        import serial  # opsiyonel bağımlılık (pyserial)
        s = serial.Serial()
        s.port, s.baudrate, s.timeout, s.write_timeout = self.port, 9600, 1, 1
        s.dtr = s.rts = False               # .NET SerialPort varsayılanı gibi: hatları kaldırma
        s.open()                            # her çağrıda aç: adaptör çıkarılıp takılırsa da çalışsın
        try:
            s.write(data)
            s.flush()
        finally:
            s.close()

    def open(self, pulse_ms: int | None = None) -> RelayResult:
        t0 = time.perf_counter()
        try:
            self._write(str(self.channel).encode())
        except (OSError, ValueError, ImportError) as e:   # SerialException OSError'dan türer
            self.online = False
            return RelayResult(ok=False, detail=f"RS232 röle ({self.port}): {e}")
        self.online = True
        return RelayResult(ok=True, detail=f"rs232 {self.port} kanal {self.channel}",
                           latency_ms=round((time.perf_counter() - t0) * 1000, 1))

    def status(self) -> dict | None:
        # Kart cevap vermediği için sadece portun takılı olduğuna bakılır.
        ports = {p["device"].upper(): p for p in list_serial_ports()}
        p = ports.get(self.port.upper())
        self.online = p is not None
        self.last_status = ({"device": p["name"], "port": self.port, "channel": self.channel} if p
                            else {"error": f"{self.port} seri portu bulunamadı"})
        return self.last_status


def list_serial_ports() -> list[dict]:
    """Takılı seri portlar (USB-RS232 adaptör dahil). pyserial yoksa boş liste."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [{"device": p.device, "name": p.description or p.device} for p in list_ports.comports()]


def list_hid_relays() -> list[dict]:
    """Takılı dcttech HID röleler (ayar ekranında seçim için). hidapi yoksa boş liste."""
    try:
        import hid
    except ImportError:
        return []
    out = []
    for d in hid.enumerate(HidRelay.VID, HidRelay.PID):
        name = d.get("product_string") or ""
        n = name.removeprefix("USBRelay")
        out.append({"name": name, "channels": int(n) if n.isdigit() else 8})
    return out


def make_relay(cfg: RelayCfg) -> BaseRelay:
    url = (cfg.url or "").strip().lower()
    if not url or url == "mock":
        return MockRelay()
    if url.startswith("usb-hid"):
        return HidRelay(cfg, int(url.partition(":")[2] or 1))
    if url.startswith("rs232:"):
        return SerialRelay(cfg)
    return EspRelay(cfg)
