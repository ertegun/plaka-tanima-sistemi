"""Yapılandırma: config.yaml + ortam değişkenleri. Windows ve Linux'ta aynı çalışır."""
from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator


class CameraCfg(BaseModel):
    sub_url: str = ""
    main_url: str = ""
    # Çokgen köşeleri (oran, 0–1). Eski [x1, y1, x2, y2] dikdörtgen biçimi de kabul edilir.
    roi: list[tuple[float, float]] = Field(default_factory=lambda: [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
    motion_threshold: float = 0.012
    burst_frames: int = 15
    burst_interval_s: float = 0.12
    min_reads: int = 3

    @field_validator("roi", mode="before")
    @classmethod
    def _rect_to_polygon(cls, v):
        if isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(n, (int, float)) for n in v):
            x1, y1, x2, y2 = v
            return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        return v


class RelayCfg(BaseModel):
    url: str = "mock"
    token: str = ""
    pulse_ms: int = 700
    timeout_s: float = 2.0


class GateCfg(BaseModel):
    id: str
    name: str
    direction: str = "entry"        # entry | exit | both
    open_on_exit: bool = False
    enabled: bool = True
    camera: CameraCfg = Field(default_factory=CameraCfg)
    relay: RelayCfg = Field(default_factory=RelayCfg)


class DecisionCfg(BaseModel):
    t_high: float = 0.80
    t_low: float = 0.55
    guest_t_high: float | None = 0.85
    margin_min: float = 0.08
    min_matching_chars: int = 5
    require_city_code: bool = True
    cooldown_s: float = 8.0
    anti_passback: bool = False      # sadece çıkış da kameralıysa açın
    weights: dict[str, float] = Field(default_factory=lambda: {"ocr": 0.75, "consistency": 0.25})


class AlprCfg(BaseModel):
    enabled: bool = True
    detector_model: str = "yolo-v9-t-384-license-plate-end2end"
    ocr_model: str = "cct-xs-v2-global-model"
    providers: list[str] = Field(default_factory=lambda: ["CPUExecutionProvider"])


class VideoCfg(BaseModel):
    """Geçiş klibi (M1.10): hareketin başından bariyer açılışına kadar alt akıştan düşük çözünürlüklü video.
    Sürekli gerekmediği için varsayılan kapalı; Ayarlar sayfasından açılır. Kapalıyken de hareket → karar →
    açılış süreleri olaya yazılır."""
    enabled: bool = False
    width: int = 480          # piksel (yükseklik orana göre)
    fps: float = 5.0
    pre_s: float = 2.0        # hareketten önceki kısım
    post_s: float = 2.0       # açılıştan sonra kayda devam
    max_s: float = 90.0       # şüpheli olayda görevlinin açmasını en fazla bu kadar bekle


class SiteCfg(BaseModel):
    """KVKK aydınlatma metnindeki veri sorumlusu bilgileri (arayüzden düzenlenir)."""
    name: str = ""
    address: str = ""
    email: str = ""
    phone: str = ""


class HttpCfg(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8585


class Settings(BaseModel):
    data_dir: Path = Path("data")
    http: HttpCfg = Field(default_factory=HttpCfg)
    secret_key: str = "dev-secret-change-me"
    retention_days: int = 30          # geçiş görüntüleri (gün)
    event_retention_days: int = 365   # geçiş kayıtları ve biten misafir izinleri
    label_retention_days: int = 730   # etiketli olaylar ve görüntüleri (eğitim verisi)
    site: SiteCfg = Field(default_factory=SiteCfg)
    alpr: AlprCfg = Field(default_factory=AlprCfg)
    video: VideoCfg = Field(default_factory=VideoCfg)
    decision: DecisionCfg = Field(default_factory=DecisionCfg)
    gates: list[GateCfg] = Field(default_factory=list)
    dev_mode: bool = True           # simülasyon uçlarını açar
    update_repo: str = "ertegun/plaka-tanima-sistemi"   # arayüzden güncelleme: GitHub release (git klonu değilse)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "plaka.db"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"

    def gate(self, gate_id: str) -> GateCfg | None:
        return next((g for g in self.gates if g.id == gate_id), None)


def load_settings(path: str | os.PathLike | None = None) -> Settings:
    path = Path(path or os.environ.get("PB_CONFIG", "config.yaml"))
    raw: dict = {}
    if path.exists():
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    s = Settings(**raw)
    # data_dir config dosyasına göre göreli
    if not s.data_dir.is_absolute():
        s.data_dir = (path.resolve().parent / s.data_dir).resolve()
    if env := os.environ.get("PB_DATA_DIR"):
        s.data_dir = Path(env)
    if env := os.environ.get("PB_SECRET_KEY"):
        s.secret_key = env
    s.data_dir.mkdir(parents=True, exist_ok=True)
    s.images_dir.mkdir(parents=True, exist_ok=True)
    return s
