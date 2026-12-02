import io
import zipfile

import pytest

from app.api import maintenance


@pytest.fixture()
def launched(monkeypatch):
    calls = []
    monkeypatch.setattr(maintenance.platform, "run_detached", lambda cmd, work: calls.append(cmd))
    return calls


def _zip(names):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n in names:
            z.writestr(n, "x")
    return b.getvalue()


def test_backups_and_restore(client, launched):
    c = client
    kinds = lambda: [b["kind"] for b in c.get("/api/maintenance/backups").json()]
    assert kinds() == ["gunluk"]                                       # açılışta günlük yedek alındı
    import time
    time.sleep(1.01)                                                   # klasör adı saniye çözünürlüklü
    name = c.post("/api/maintenance/backups").json()["name"]
    lst = c.get("/api/maintenance/backups").json()
    assert lst[0]["name"] == name and lst[0]["kind"] == "elle" and lst[0]["size"] > 0
    assert kinds() == ["elle", "gunluk"]
    r = c.get(f"/api/maintenance/backups/{name}/download")
    assert r.status_code == 200 and r.content[:15] == b"SQLite format 3"
    assert c.get("/api/maintenance/backups/..%2F..%2Fx/download").status_code == 404
    assert c.post("/api/maintenance/backups/yok/restore").status_code == 404

    assert c.post(f"/api/maintenance/backups/{name}/restore").status_code == 200
    assert launched[-1].endswith(f"-Arayuz -YedekGeriYukle {name}")
    st = c.get("/api/maintenance/info").json()["status"]
    assert st["durum"] == "calisiyor" and st["islem"] == "geri-yukleme"
    assert c.post("/api/maintenance/restart").status_code == 200        # yeniden başlatma kilide takılmaz
    assert c.post(f"/api/maintenance/backups/{name}/restore").status_code == 409   # iş sürerken ikincisi yok


def test_upload_validation(client, launched):
    c = client
    up = lambda data: c.post("/api/maintenance/update/upload", files={"file": ("a.zip", data)})
    assert up(b"zip degil").status_code == 400
    assert up(_zip(["baska/dosya.txt"])).status_code == 400
    assert not launched
    r = up(_zip(["./backend/app/main.py", "./SURUM.txt"]))             # tar -a ile üretilen yollar ./ ile başlar
    assert r.status_code == 200, r.text
    assert "-Zip" in launched[-1] and "yuklenen-guncelleme.zip" in launched[-1]


def test_rollback_needs_previous(client, launched, monkeypatch, tmp_path):
    monkeypatch.setattr(maintenance, "ROOT", tmp_path)
    assert client.post("/api/maintenance/rollback").status_code == 400
    (tmp_path / "onceki-surum").mkdir()
    assert client.post("/api/maintenance/rollback").status_code == 200
    assert launched[-1].endswith("-GeriAl")


def test_guard_cannot_maintain(client):
    c = client
    c.post("/api/users", json={"username": "g", "password": "1234", "role": "guard"})
    c.post("/api/auth/login", json={"username": "g", "password": "1234"})
    assert c.get("/api/maintenance/backups").status_code == 403
    assert c.post("/api/maintenance/restart").status_code == 403
