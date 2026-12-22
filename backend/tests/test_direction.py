"""İki yönlü kapıda hareketten yön çıkmazsa içeride/dışarıda durumuna bakılır."""


def _sim(c, text):
    c.app_ref.state.processor.gates["giris"].last_open_ts = None   # bekleme süresi (R6) testi bozmasın
    r = c.post("/api/dev/simulate", json={"gate_id": "giris", "reads": [{"text": text, "conf": 0.95}] * 6})
    assert r.status_code == 200, r.text
    return r.json()


def test_unsure_direction_uses_presence(client):
    c = client
    g = c.get("/api/settings/gates").json()[0]
    g["direction"] = "both"
    assert c.put("/api/settings/gates/giris", json=g).status_code == 200
    vid = c.post("/api/vehicles", json={"plate": "34ABC123"}).json()["id"]
    assert _sim(c, "34ABC123")["direction"] == "entry"     # dışarıda → giriş
    ev = _sim(c, "34ABC123")                               # artık içeride → çıkış
    assert ev["direction"] == "exit" and ev["reasons"]["direction_from"] == "presence"
    assert next(v for v in c.get("/api/vehicles").json() if v["id"] == vid)["presence"] != "inside"
    assert _sim(c, "34ABC123")["direction"] == "entry"
