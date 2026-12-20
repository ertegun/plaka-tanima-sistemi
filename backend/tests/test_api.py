"""Uçtan uca API testi: mock röle + simülasyon ucu ile kamera olmadan tam akış."""
from fastapi.testclient import TestClient

from app.main import create_app
from app.vision.alpr import Recognizer


def _sim(c, text, gate="giris", conf=0.95, n=6):
    r = c.post("/api/dev/simulate", json={"gate_id": gate, "reads": [{"text": text, "conf": conf}] * n})
    assert r.status_code == 200, r.text
    return r.json()


def test_auth_required():
    import pathlib
    import tempfile

    from app.core.config import Settings as S
    d = pathlib.Path(tempfile.mkdtemp())
    app = create_app(S(data_dir=d), recognizer=Recognizer(), start_workers=False)
    with TestClient(app) as c:
        assert c.get("/api/vehicles").status_code == 401


def test_full_flow(client):
    c = client
    unit = c.post("/api/units", json={"block": "A", "number": "12", "owner_name": "Test"}).json()
    v = c.post("/api/vehicles", json={"plate": "34 abc 123", "unit_id": unit["id"]}).json()
    assert v["plate"] == "34ABC123"
    assert c.post("/api/vehicles", json={"plate": "34ABC123"}).status_code == 409

    relay = c.app_ref.state.processor.gates["giris"].relay

    # 1) Kayıtlı araç, bir karakteri karışık okunmuş → otomatik açılır
    ev = _sim(c, "34A8C123")
    assert ev["decision"] == "auto_open"
    assert ev["vehicle_id"] == v["id"]
    assert len(relay.calls) == 1
    # tablolarda sahip/daire görünür
    row = c.get("/api/events?limit=1").json()["items"][0]
    assert (row["owner_name"], row["unit_label"]) == ("Test", "A 12")

    # 2) Tanınmayan araç → reddedilir, röle çalışmaz
    ev = _sim(c, "16PQR901")
    assert ev["decision"] == "denied"
    assert len(relay.calls) == 1

    # 2b) Aynı araç cooldown süresinde tekrar → sadece kayıt (R6)
    ev = _sim(c, "34ABC123")
    assert ev["decision"] == "logged"
    c.app_ref.state.processor.gates["giris"].last_open_ts = None

    # 3) Çok kötü okuma → şüpheli kuyruğu, onayla açılır ve etiket oluşur
    ev = _sim(c, "3?A?C1?3", conf=0.4)
    assert ev["decision"] in ("suspicious", "denied")
    if ev["decision"] == "suspicious":
        q = c.get("/api/queue").json()
        assert any(e["id"] == ev["id"] for e in q)
        r = c.post(f"/api/events/{ev['id']}/resolve", json={"approve": True}).json()
        assert r["decision"] == "manual_open"
        assert len(relay.calls) == 2

    # 4) Çıkış kapısı: sadece kayıt
    ev = _sim(c, "34ABC123", gate="cikis")
    assert ev["decision"] == "logged"

    # 5) Manuel açma
    r = c.post("/api/gates/giris/open", json={}).json()       # sebep sorulmaz
    assert r["decision"] == "manual_open" and r["relay_ok"]
    import numpy as np  # kamera karesi varsa kaydedilir
    c.app_ref.state.workers["giris"] = type("W", (), {"snapshot": lambda self: np.zeros((48, 64, 3), np.uint8)})()
    r = c.post("/api/gates/giris/open", json={}).json()
    assert r["snapshot_path"] and c.get(f"/api/images/{r['snapshot_path']}").status_code == 200
    del c.app_ref.state.workers["giris"]

    # 6) Etiketleme
    evs = c.get("/api/events", params={"unlabeled": True}).json()
    assert evs["total"] >= 1
    eid = evs["items"][0]["id"]
    assert c.post(f"/api/events/{eid}/label", json={"vote": "fix", "true_plate": "34ABC123"}).status_code == 200
    st = c.get("/api/labels/stats").json()
    assert st["labeled"] >= 1

    vs = c.get("/api/vehicles").json()
    assert vs[0]["presence"] in ("inside", "outside")


def test_guest_single_use(client):
    c = client
    g = c.post("/api/guests", json={"plate": "06 XY 4512", "kind": "single", "hours": 4}).json()
    assert g["status"] == "active"
    ev = _sim(c, "06XY4512")
    assert ev["decision"] == "auto_open"            # misafir eşiği 0.85, tam okuma geçer
    guests = c.get("/api/guests").json()
    assert guests[0]["status"] == "inside"
    ev2 = _sim(c, "06XY4512")
    assert ev2["decision"] != "auto_open"           # tek seferlik: ikinci giriş açılmaz
    _sim(c, "06XY4512", gate="cikis")
    assert c.get("/api/guests", params={"all": True}).json()[0]["status"] == "used"


def test_decision_settings(client):
    c = client
    d = c.get("/api/settings/decision").json()
    d["t_high"] = 0.9
    assert c.put("/api/settings/decision", json=d).status_code == 200
    d["t_low"] = 0.95
    assert c.put("/api/settings/decision", json=d).status_code == 400


def test_websocket_receives_event(client):
    c = client
    c.post("/api/vehicles", json={"plate": "34KLM777"})
    with c.websocket_connect("/api/ws") as ws:
        _sim(c, "34KLM777")
        msg = ws.receive_json()
        assert msg["type"] == "event"
        assert msg["data"]["read_text"] == "34KLM777"


def test_accounts_and_guard_limits(client):
    c = client
    assert c.post("/api/users", json={"username": "kemal", "password": "123", "role": "guard"}).status_code == 400
    assert c.post("/api/users", json={"username": "kemal", "password": "1234", "role": "guard"}).status_code == 200
    c.post("/api/users", json={"username": "sakin", "password": "1234", "role": "resident"})

    c.post("/api/auth/logout")
    acc = c.get("/api/auth/accounts").json()                # oturum gerekmez, sakin listelenmez
    assert [(a["username"], a["role"]) for a in acc] == [("admin", "admin"), ("kemal", "guard")]

    r = c.post("/api/auth/login", json={"username": "kemal", "password": "1234"})
    assert r.status_code == 200 and "Max-Age=315360000" in r.headers["set-cookie"]   # süresiz oturum
    assert c.post("/api/gates/giris/open", json={}).status_code == 200              # bariyeri açabilir
    assert c.get("/api/events?limit=5").status_code == 200                           # canlı ekran
    for method, url, body in (("post", "/api/units", {"block": "A", "number": "1"}),
                              ("post", "/api/vehicles", {"plate": "34ABC123"}),
                              ("post", "/api/guests", {"plate": "06XY4512", "kind": "single", "hours": 4}),
                              ("post", "/api/events/1/resolve", {"action": "dismiss"}),
                              ("get", "/api/units", None), ("get", "/api/vehicles", None),
                              ("get", "/api/guests", None)):
        assert getattr(c, method)(url, **({"json": body} if body else {})).status_code == 403, url


def test_kvkk_site_settings(client, tmp_path):
    r = client.get("/api/settings/kvkk").json()
    assert r["retention_days"] == 30 and r["event_retention_days"] == 365 and r["label_retention_days"] == 730
    assert r["site"]["name"] == ""
    site = {"name": " BGK Park Evleri ", "address": "Bağcılar", "email": "", "phone": ""}
    assert client.put("/api/settings/site", json=site).status_code == 200
    assert client.get("/api/settings/kvkk").json()["site"]["name"] == "BGK Park Evleri"
    import json
    assert json.loads((tmp_path / "runtime.json").read_text("utf-8"))["site"]["name"] == "BGK Park Evleri"


def test_live_mjpeg_streams_frames(client, monkeypatch):
    import numpy as np

    import app.api.gates as gates_api

    monkeypatch.setattr(gates_api, "LIVE_IDLE_S", 0.3)   # yeni kare gelmeyince akış kapansın

    class Main:
        seq = 0

        def latest(self):
            if self.seq < 3:
                self.seq += 1
            return np.zeros((576, 704, 3), np.uint8), 0.0, self.seq

    w = type("W", (), {})()
    w.main = Main()
    w.cfg = client.app_ref.state.settings.gates[0]
    client.app_ref.state.workers["giris"] = w
    try:
        r = client.get("/api/gates/giris/live.mjpg")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("multipart/x-mixed-replace")
        assert r.content.count(b"--frame\r\nContent-Type: image/jpeg") == 3
        assert client.get("/api/gates/cikis/live.mjpg").status_code == 503
    finally:
        del client.app_ref.state.workers["giris"]


def test_blacklist(client):
    c = client
    c.post("/api/vehicles", json={"plate": "34ABC123"})
    b = c.post("/api/blacklist", json={"plate": "34 abc 123", "note": "aidat"}).json()
    assert b["plate"] == "34ABC123"
    assert c.post("/api/blacklist", json={"plate": "34ABC123"}).status_code == 409
    relay = c.app_ref.state.processor.gates["giris"].relay
    ev = _sim(c, "34ABC123")
    assert ev["decision"] == "denied" and not relay.calls
    assert c.get("/api/events?limit=1").json()["items"][0]["owner_name"] == "KARA LİSTE · aidat"
    assert c.delete(f"/api/blacklist/{b['id']}").json()["ok"]
    assert _sim(c, "34ABC123")["decision"] == "auto_open"
