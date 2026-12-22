"""Otopark kapasitesi ve doluluk."""


def _sim(c, text, gate):
    r = c.post("/api/dev/simulate", json={"gate_id": gate, "reads": [{"text": text, "conf": 0.95}] * 6})
    assert r.status_code == 200, r.text
    return r.json()


def test_parking_occupancy(client):
    c = client
    assert c.get("/api/parkings").json() == []
    assert c.put("/api/settings/parkings", json=[{"id": "A B", "name": "x"}]).status_code == 400
    assert c.put("/api/settings/parkings", json=[{"id": "a", "name": "A"}, {"id": "a", "name": "B"}]).status_code == 400
    r = c.put("/api/settings/parkings", json=[{"id": "ana", "name": "Ana otopark", "capacity": 10},
                                              {"id": "b", "name": "B blok", "capacity": 0}])
    assert r.status_code == 200, r.text
    c.post("/api/vehicles", json={"plate": "34ABC123"})
    c.post("/api/vehicles", json={"plate": "06XY4512"})
    # giris kapısının otoparkı yok → ilk otoparka sayılır
    assert _sim(c, "34ABC123", "giris")["decision"] == "auto_open"
    g = c.get("/api/settings/gates").json()[0]
    g["parking"], g["door"] = "b", "Ana kapı"
    assert c.put("/api/settings/gates/giris", json=g).status_code == 200
    assert next(x for x in c.get("/api/gates").json() if x["id"] == "giris")["door"] == "Ana kapı"
    c.app_ref.state.processor.gates["giris"].last_open_ts = None   # bekleme süresi (R6) testi bozmasın
    assert _sim(c, "06XY4512", "giris")["decision"] == "auto_open"
    occ = {p["id"]: p for p in c.get("/api/parkings").json()}
    assert (occ["ana"]["inside"], occ["ana"]["free"]) == (1, 9)
    assert (occ["b"]["inside"], occ["b"]["free"]) == (1, None)
    _sim(c, "34ABC123", "cikis")
    assert {p["id"]: p["inside"] for p in c.get("/api/parkings").json()} == {"ana": 0, "b": 1}


def test_presence_fix(client):
    c = client
    c.put("/api/settings/parkings", json=[{"id": "ana", "name": "Ana", "capacity": 5}])
    vid = c.post("/api/vehicles", json={"plate": "34ABC123"}).json()["id"]
    assert c.put(f"/api/vehicles/{vid}/presence", json={"state": "x"}).status_code == 400
    assert c.put(f"/api/vehicles/{vid}/presence", json={"state": "inside"}).status_code == 200
    assert c.get("/api/parkings").json()[0]["inside"] == 1
    v = c.get("/api/vehicles").json()[0]
    assert c.put(f"/api/vehicles/{vid}", json={**v, "note": "x"}).status_code == 200
    assert c.get("/api/parkings").json()[0]["inside"] == 1     # plaka aynı: durum korunur
    assert c.put(f"/api/vehicles/{vid}", json={**v, "plate": "06XY4512"}).status_code == 200
    assert c.get("/api/parkings").json()[0]["inside"] == 0     # plaka değişti: dışarıda
