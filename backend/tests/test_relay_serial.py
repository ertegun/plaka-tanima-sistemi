import sys
import types

import pytest

from app.core.config import GateCfg, RelayCfg
from app.relay.client import SerialRelay, make_relay
from app.services.gate_admin import validate_gate


class FakeSerial:
    log: list
    fail = False

    def __init__(self):
        self.dtr = self.rts = None

    def open(self):
        if FakeSerial.fail:
            raise OSError("could not open port")
        FakeSerial.log.append(("open", self.port, self.baudrate, self.dtr, self.rts))

    def write(self, data):
        FakeSerial.log.append(("write", data))

    def flush(self):
        pass

    def close(self):
        FakeSerial.log.append(("close",))


def _fake_serial(monkeypatch, ports=("COM3",)):
    FakeSerial.log, FakeSerial.fail = [], False
    lp = types.SimpleNamespace(comports=lambda: [types.SimpleNamespace(device=d, description="USB-SERIAL CH340")
                                                 for d in ports])
    tools = types.SimpleNamespace(list_ports=lp)
    monkeypatch.setitem(sys.modules, "serial", types.SimpleNamespace(Serial=FakeSerial, tools=tools))
    monkeypatch.setitem(sys.modules, "serial.tools", tools)
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", lp)


def test_sends_channel_digit_like_masterpts(monkeypatch):
    _fake_serial(monkeypatch)
    r = make_relay(RelayCfg(url="rs232:COM3:2"))
    assert isinstance(r, SerialRelay) and (r.port, r.channel) == ("COM3", 2)
    assert r.open().ok and r.online
    assert FakeSerial.log == [("open", "COM3", 9600, False, False), ("write", b"2"), ("close",)]
    assert r.status()["device"] == "USB-SERIAL CH340"


def test_port_missing(monkeypatch):
    _fake_serial(monkeypatch, ports=())
    FakeSerial.fail = True
    r = make_relay(RelayCfg(url="rs232:COM9:1"))
    res = r.open()
    assert not res.ok and "COM9" in res.detail and not r.online
    assert "error" in r.status()


@pytest.mark.parametrize("url,ok", [("rs232:COM3:1", True), ("rs232:/dev/ttyUSB0:3", True),
                                    ("rs232:COM3:4", False), ("rs232:COM3", False)])
def test_validate(url, ok):
    g = GateCfg(id="g", name="g", relay=RelayCfg(url=url))
    if ok:
        validate_gate(g)
    else:
        with pytest.raises(ValueError):
            validate_gate(g)
