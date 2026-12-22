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


def test_git_up_to_date_without_launch(client, launched, monkeypatch, tmp_path):
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(maintenance, "ROOT", tmp_path)
    heads = {"HEAD": "abc123", "@{u}": "abc123", "HEAD..@{u}": "0"}
    monkeypatch.setattr(maintenance, "_git", lambda *a, timeout=10: "" if a[0] == "fetch" else heads.get(a[-1]))
    assert client.get("/api/maintenance/update/check").json() == \
        {"available": False, "current": "abc123", "latest": "abc123", "behind": 0}
    r = client.post("/api/maintenance/update/online").json()
    assert r["started"] is False and "Zaten güncel" in r["message"] and not launched
    heads.update({"@{u}": "def456", "HEAD..@{u}": "0"})       # yerel ileride (geliştirici makinesi): güncelleme yok
    assert client.get("/api/maintenance/update/check").json()["available"] is False
    heads["HEAD..@{u}"] = "3"
    chk = client.get("/api/maintenance/update/check").json()
    assert chk["available"] is True and chk["behind"] == 3 and chk["latest"] == "def456"
    assert client.post("/api/maintenance/update/online").json()["started"] is True and launched
    monkeypatch.setattr(maintenance, "_git", lambda *a, timeout=10: None)    # internet yok
    assert client.post("/api/maintenance/update/online").status_code == 502


def test_not_a_service_gives_clear_error(monkeypatch, tmp_path):
    import os

    from app import platform
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setenv("USERNAME", "erte")
    with pytest.raises(RuntimeError, match="servisi olarak çalışmıyor"):
        platform.run_detached("echo", tmp_path)
    monkeypatch.setenv("USERNAME", "PC01$")
    assert platform.is_service()
