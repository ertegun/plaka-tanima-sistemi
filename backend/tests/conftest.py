"""Ortak test fikstürleri."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import GateCfg, RelayCfg, Settings
from app.main import create_app
from app.vision.alpr import Recognizer


@pytest.fixture()
def client(tmp_path):
    s = Settings(data_dir=tmp_path, secret_key="test",
                 gates=[GateCfg(id="giris", name="Giriş", relay=RelayCfg(url="mock")),
                        GateCfg(id="cikis", name="Çıkış", direction="exit",
                                relay=RelayCfg(url="mock"))])
    app = create_app(s, recognizer=Recognizer(), start_workers=False)
    with TestClient(app) as c:
        pw = (tmp_path / "ILK_ADMIN_PAROLASI.txt").read_text().split("parola: ")[1].split()[0]
        r = c.post("/api/auth/login", json={"username": "admin", "password": pw})
        assert r.status_code == 200
        c.app_ref = app
        yield c
