"""Bakım (admin): sürüm güncelleme, servisi yeniden başlatma, veritabanı yedekleri.

Güncelleme/geri yükleme işini deploy/windows/guncelle.ps1 yapar (servisi durdurur, yedek alır, açılmazsa geri döner);
burası sadece başlatır. Sonuç data/guncelleme-durum.json'a, çıktı data/logs/guncelleme.log'a yazılır.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import urllib.request
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from .. import platform
from ..core.config import Settings
from ..db.models import AuditLog, User
from ..db.session import session_scope
from ..tools.backup import backups_dir, list_backups, make_backup
from ..tools.training_data import export as export_training
from .deps import actor, require_admin

router = APIRouter(prefix="/api/maintenance", tags=["maintenance"])
ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "deploy" / "windows" / "guncelle.ps1"


def _s(request: Request) -> Settings:
    return request.app.state.settings


def _status_path(s: Settings) -> Path:
    return s.data_dir / "guncelleme-durum.json"


def _read_status(s: Settings) -> dict | None:
    try:
        return json.loads(_status_path(s).read_text(encoding="utf-8-sig"))   # PowerShell BOM'lu yazar
    except (OSError, ValueError):
        return None


def _git(*args: str, timeout: int = 10) -> str | None:
    """Çıktı; hata/zaman aşımında None."""
    try:
        r = subprocess.run(["git", "-c", f"safe.directory={ROOT.as_posix()}", "-C", str(ROOT), *args],
                           capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _version() -> str:
    f = ROOT / "SURUM.txt"
    if f.exists():
        return f.read_text(encoding="utf-8").strip().splitlines()[0]
    if (ROOT / ".git").exists():
        return _git("log", "-1", "--format=%cd-%h", "--date=format:%Y%m%d-%H%M") or "git"
    return "bilinmiyor"


def _launch(request: Request, user: User, islem: str, args: str) -> dict:
    s = _s(request)
    st = _read_status(s)
    if st and st.get("durum") == "calisiyor" and \
            datetime.fromisoformat(st["zaman"]) > datetime.now() - timedelta(minutes=30):
        raise HTTPException(409, "Başka bir bakım işlemi sürüyor")
    _status_path(s).write_text(json.dumps({"durum": "calisiyor", "islem": islem, "mesaj": "",
                                           "zaman": datetime.now().isoformat(timespec="seconds")}), encoding="utf-8")
    try:
        platform.run_detached(f'powershell -NoProfile -ExecutionPolicy Bypass -File "{SCRIPT}" -Arayuz {args}',
                              s.data_dir / "updates")
    except RuntimeError as e:
        _status_path(s).unlink(missing_ok=True)
        raise HTTPException(500, str(e)) from e
    with session_scope() as db:
        db.add(AuditLog(user=actor(user), action=f"maintenance_{islem}", target=args.strip()))
        db.commit()
    return {"ok": True, "started": True, "message": "Başlatıldı. Servis birazdan yeniden başlayacak."}


@router.get("/info")
def info(request: Request, _: User = Depends(require_admin)):
    s = _s(request)
    log = s.data_dir / "logs" / "guncelleme.log"
    return {"version": _version(), "install": "git" if (ROOT / ".git").exists() else "zip",
            "can_rollback": (ROOT / "onceki-surum").exists(), "repo": s.update_repo,
            "service": platform.is_service(),
            "status": _read_status(s),
            "log": "\n".join(log.read_text(encoding="utf-8-sig", errors="replace").splitlines()[-200:])
            if log.exists() else ""}


def _check(s: Settings) -> tuple[dict, dict | None]:
    """GitHub'da yeni sürüm var mı: ({available, current, latest, behind}, zip kurulumunda indirilecek paket)."""
    if (ROOT / ".git").exists():                     # git klonu: guncelle.ps1 git pull yapar
        if _git("fetch", "-q", timeout=60) is None:
            raise HTTPException(502, "GitHub'a ulaşılamadı (internet yok mu?). İnternet yoksa: Zip yükle")
        head, upstream = _git("rev-parse", "--short", "HEAD"), _git("rev-parse", "--short", "@{u}")
        if not head or not upstream:
            raise HTTPException(500, "Git dalının GitHub karşılığı bulunamadı")
        behind = int(_git("rev-list", "--count", "HEAD..@{u}") or 0)   # yerelde fazla commit güncelleme sayılmaz
        return {"available": behind > 0, "current": head, "latest": upstream, "behind": behind}, None
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{s.update_repo}/releases/latest",
                                     headers={"User-Agent": "plaka-bariyer", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            rel = json.load(r)
    except OSError as e:
        raise HTTPException(502, f"GitHub'a ulaşılamadı (internet yok mu?): {e}") from e
    asset = next((a for a in rel.get("assets", [])
                  if a["name"].startswith("plaka-guncelleme-") and a["name"].endswith(".zip")), None)
    if not asset:
        raise HTTPException(404, f"Son sürümde ({rel.get('tag_name')}) güncelleme paketi yok")
    latest = asset["name"].removeprefix("plaka-guncelleme-").removesuffix(".zip")
    return {"available": _version() not in asset["name"], "current": _version(), "latest": latest, "behind": None}, asset


@router.get("/update/check")
def update_check(request: Request, _: User = Depends(require_admin)):
    return _check(_s(request))[0]


@router.post("/update/online")
def update_online(request: Request, user: User = Depends(require_admin)):
    s = _s(request)
    chk, asset = _check(s)
    if not chk["available"]:
        return {"ok": True, "started": False, "message": f"Zaten güncel ({chk['current']})"}
    if not asset:
        return _launch(request, user, "guncelleme", "")
    # shortcut: indirme istek içinde yapılır (büyük paket birkaç dk sürebilir); yavaşsa arka plana al
    dest = _updates_dir(s) / asset["name"]
    try:
        with urllib.request.urlopen(urllib.request.Request(asset["browser_download_url"],
                                                           headers={"User-Agent": "plaka-bariyer"}), timeout=60) as r, \
                open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    except OSError as e:
        dest.unlink(missing_ok=True)
        raise HTTPException(502, f"Paket indirilemedi: {e}") from e
    _check_zip(dest)
    return _launch(request, user, "guncelleme", f'-Zip "{dest}"')


@router.post("/update/upload")
def update_upload(request: Request, file: UploadFile = File(...), user: User = Depends(require_admin)):
    dest = _updates_dir(_s(request)) / "yuklenen-guncelleme.zip"
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    _check_zip(dest)
    return _launch(request, user, "guncelleme", f'-Zip "{dest}"')


@router.post("/rollback")
def rollback(request: Request, user: User = Depends(require_admin)):
    if not (ROOT / "onceki-surum").exists():
        raise HTTPException(400, "Önceki sürüm yok (sadece zip ile yapılan güncellemelerden sonra)")
    return _launch(request, user, "geri-al", "-GeriAl")


@router.post("/restart")
def restart(request: Request, user: User = Depends(require_admin)):
    s = _s(request)
    try:
        platform.run_detached("net stop PlakaBariyer & net start PlakaBariyer", s.data_dir / "updates")
    except RuntimeError as e:
        raise HTTPException(500, str(e)) from e
    with session_scope() as db:
        db.add(AuditLog(user=actor(user), action="maintenance_restart"))
        db.commit()
    return {"ok": True, "started": True, "message": "Servis yeniden başlatılıyor"}


@router.get("/backups")
def backups(request: Request, _: User = Depends(require_admin)):
    return list_backups(_s(request))


@router.post("/backups")
def backup_now(request: Request, user: User = Depends(require_admin)):
    out = make_backup(_s(request), "elle")
    with session_scope() as db:
        db.add(AuditLog(user=actor(user), action="backup", target=out.name))
        db.commit()
    return {"ok": True, "name": out.name}


@router.get("/backups/{name}/download")
def backup_download(name: str, request: Request, _: User = Depends(require_admin)):
    return FileResponse(_backup(request, name) / "plaka.db", filename=f"plaka-{name}.db")


@router.get("/training-export")
def training_export(request: Request, since: str | None = None, user: User = Depends(require_admin)):
    """Eğitim verisi (M9.1): plaka kesitleri, fotoğraflar, okumalar ve etiketler tek zip.
    Kişisel bilgi (isim, daire, telefon) içermez. Geliştirme PC'sinde
    `python -m app.tools.training_data import <zip>` ile alınır."""
    try:
        start = datetime.fromisoformat(since) if since else None
    except ValueError:
        raise HTTPException(400, "since: YYYY-AA-GG") from None
    out = export_training(_s(request), start)
    with session_scope() as db:
        db.add(AuditLog(user=actor(user), action="training_export", target=out.name,
                        detail={"since": since, "size": out.stat().st_size}))
        db.commit()
    return FileResponse(out, filename=out.name, media_type="application/zip")


@router.post("/backups/{name}/restore")
def backup_restore(name: str, request: Request, user: User = Depends(require_admin)):
    _backup(request, name)
    return _launch(request, user, "geri-yukleme", f"-YedekGeriYukle {name}")


def _backup(request: Request, name: str) -> Path:
    if name not in {b["name"] for b in list_backups(_s(request))}:   # yol enjeksiyonuna da kapalı
        raise HTTPException(404, "Yedek bulunamadı")
    return backups_dir(_s(request)) / name


def _updates_dir(s: Settings) -> Path:
    d = s.data_dir / "updates"
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("*.zip"):
        old.unlink(missing_ok=True)
    return d


def _check_zip(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as z:
            names = {n.removeprefix("./") for n in z.namelist()}
    except zipfile.BadZipFile as e:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "Dosya zip değil") from e
    if "backend/app/main.py" not in names:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "Bu bir güncelleme paketi değil (plaka-guncelleme-*.zip bekleniyor)")
