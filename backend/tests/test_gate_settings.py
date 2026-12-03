"""M6.7: kapı/kamera/röle/ROI ayarlarının arayüzden düzenlenmesi."""
import json

from fastapi.testclient import TestClient

from app.core.config import GateCfg, RelayCfg, Settings
from app.main import create_app
from app.vision.alpr import Recognizer


def _gate(**kw):
    g = {"id": "otopark", "name": "Otopark", "direction": "entry",
         "camera": {"sub_url": "", "main_url": "", "roi": [0.1, 0.2, 0.9, 0.95]},
         "relay": {"url": "mock", "token": "", "pulse_ms": 700}}
    g.update(kw)
    return g


def test_list_and_create(client):
    c = client
    ids = [g["id"] for g in c.get("/api/settings/gates").json()]
    assert ids == ["giris", "cikis"]
    r = c.post("/api/settings/gates", json=_gate())
    assert r.status_code == 200, r.text
    assert "otopark" in c.app_ref.state.processor.gates
    assert c.post("/api/settings/gates", json=_gate()).status_code == 409
    # Yeni kapı hemen simülasyonda kullanılabilir
    r = c.post("/api/dev/simulate", json={"gate_id": "otopark", "reads": [{"text": "34ABC123"}] * 4})
    assert r.status_code == 200
    # Kalıcı
    data = json.loads((c.app_ref.state.settings.data_dir / "runtime.json").read_text("utf-8"))
    assert [g["id"] for g in data["gates"]] == ["giris", "cikis", "otopark"]


def test_update_keeps_cooldown_and_validates(client):
    c = client
    proc = c.app_ref.state.processor
    proc.gates["giris"].last_open_ts = 123.0
    g = c.get("/api/settings/gates").json()[0]
    g["name"] = "Ana Kapı"
    g["camera"]["roi"] = [0.2, 0.3, 0.8, 0.9]
    r = c.put("/api/settings/gates/giris", json=g)
    assert r.status_code == 200, r.text
    assert proc.gates["giris"].cfg.name == "Ana Kapı"
    assert proc.gates["giris"].last_open_ts == 123.0
    # Eski dikdörtgen biçimi çokgene çevrilir
    assert c.app_ref.state.settings.gate("giris").camera.roi == [(0.2, 0.3), (0.8, 0.3), (0.8, 0.9), (0.2, 0.9)]
    poly = [[0.3, 0.2], [0.9, 0.4], [0.7, 1.0], [0.1, 0.8], [0.1, 0.5]]
    assert c.put("/api/settings/gates/giris", json=dict(g, camera=dict(g["camera"], roi=poly))).status_code == 200
    assert c.get("/api/settings/gates").json()[0]["camera"]["roi"] == poly

    for roi in ([[0.1, 0.1], [0.9, 0.9]], [[0.1, 0.1], [0.12, 0.1], [0.12, 0.12]], [[0, 0], [1.2, 0], [1, 1]]):
        bad = dict(g, camera=dict(g["camera"], roi=roi))
        assert c.put("/api/settings/gates/giris", json=bad).status_code == 400
    bad = dict(g, relay=dict(g["relay"], url="192.168.1.50"))
    assert c.put("/api/settings/gates/giris", json=bad).status_code == 400
    assert c.put("/api/settings/gates/giris", json=dict(g, id="baska")).status_code == 400
    assert c.put("/api/settings/gates/yok", json=dict(g, id="yok")).status_code == 404


def test_relay_switch_to_esp(client):
    c = client
    g = c.get("/api/settings/gates").json()[0]
    g["relay"] = {"url": "http://127.0.0.1:9", "token": "x", "pulse_ms": 500, "timeout_s": 0.2}
    assert c.put("/api/settings/gates/giris", json=g).status_code == 200
    from app.relay.client import EspRelay
    assert isinstance(c.app_ref.state.processor.gates["giris"].relay, EspRelay)
    # Denetim kaydına token yazılmamalı
    from sqlmodel import select

    from app.db.models import AuditLog
    from app.db.session import session_scope
    with session_scope() as s:
        row = s.exec(select(AuditLog).where(AuditLog.action == "gate_update")).first()
        assert row.detail["relay"]["token"] == "***"


def test_delete(client):
    c = client
    assert c.delete("/api/settings/gates/cikis").status_code == 200
    assert "cikis" not in c.app_ref.state.processor.gates
    assert c.delete("/api/settings/gates/cikis").status_code == 404


def test_runtime_overrides_config_on_restart(tmp_path):
    s = Settings(data_dir=tmp_path, secret_key="t",
                 gates=[GateCfg(id="giris", name="Eski", relay=RelayCfg(url="mock"))])
    (tmp_path / "runtime.json").write_text(json.dumps({"gates": [_gate()]}), "utf-8")
    app = create_app(s, recognizer=Recognizer(), start_workers=False)
    with TestClient(app):
        assert list(app.state.processor.gates) == ["otopark"]


def test_camera_test_bad_url(client):
    r = client.post("/api/settings/camera-test", json={"url": "/yok/boyle/bir/dosya.mp4"})
    assert r.status_code == 200
    assert r.json()["ok"] is False


def test_guard_cannot_edit(client):
    c = client
    c.post("/api/users", json={"username": "gorevli", "password": "123456", "role": "guard"})
    c.post("/api/auth/logout")
    assert c.post("/api/auth/login", json={"username": "gorevli", "password": "123456"}).status_code == 200
    assert c.get("/api/settings/gates").status_code == 403


def test_relay_devices_and_test(client):
    c = client
    assert isinstance(c.get("/api/settings/relay-devices").json()["usb_hid"], list)
    assert c.post("/api/settings/relay-test", json={"url": "mock", "pulse_ms": 700}).json()["ok"]
    assert c.post("/api/settings/relay-test", json={"url": "usb-hid:9", "pulse_ms": 700}).status_code == 400
