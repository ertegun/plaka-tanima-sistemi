import sys
import types

from app.core.config import RelayCfg
from app.relay.client import HidRelay, make_relay


class FakeDev:
    log: list  # _fake_hid her testte sıfırlar
    fail = False

    def open(self, vid, pid):
        if FakeDev.fail:
            raise OSError("open failed")

    def send_feature_report(self, data):
        FakeDev.log.append(list(data))

    def get_feature_report(self, rid, n):
        return [0, 81, 65, 65, 77, 90, 0, 0, 0b10]

    def get_product_string(self):
        return "USBRelay4"

    def close(self):
        pass


def _fake_hid(monkeypatch):
    FakeDev.log, FakeDev.fail = [], False
    monkeypatch.setitem(sys.modules, "hid", types.SimpleNamespace(device=FakeDev))


def test_pulse_on_then_off(monkeypatch):
    _fake_hid(monkeypatch)
    r = make_relay(RelayCfg(url="usb-hid:2", pulse_ms=100))
    assert isinstance(r, HidRelay) and r.channel == 2
    assert FakeDev.log == [[0, 0xFD, 2, 0, 0, 0, 0, 0, 0]]       # açılışta bırak
    assert r.open(100).ok
    assert [x[1] for x in FakeDev.log[1:]] == [0xFF, 0xFD]
    st = r.status()
    assert st["on"] is True and st["serial"] == "QAAMZ" and r.online


def test_unplugged(monkeypatch):
    _fake_hid(monkeypatch)
    FakeDev.fail = True
    r = make_relay(RelayCfg(url="usb-hid"))
    res = r.open(100)
    assert not res.ok and not r.online
    assert "error" in r.status()
