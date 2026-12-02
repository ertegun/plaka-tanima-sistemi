"""Platforma özgü işler (CLAUDE.md: sadece bu katmanda)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

TASK = "PlakaBariyerBakim"


def run_detached(cmd_line: str, work_dir: Path) -> None:
    """Komutu uygulamadan bağımsız başlatır: servis durdurulup yeniden başlatılırken ölmemeli.
    Windows: tek seferlik SYSTEM zamanlanmış görevi (servis SYSTEM olarak çalıştığı için yetkisi var).
    NSSM servisi durdururken uygulamanın alt süreçlerini de öldürdüğü için doğrudan subprocess kullanılmaz."""
    if os.name != "nt":
        raise RuntimeError("Arayüzden güncelleme/yeniden başlatma şimdilik sadece Windows'ta var")
    work_dir.mkdir(parents=True, exist_ok=True)
    bat = work_dir / "bakim.cmd"   # /TR en fazla 261 karakter: uzun komut dosyaya yazılır
    bat.write_text(f"@echo off\r\nchcp 65001 >nul\r\n{cmd_line}\r\n", encoding="utf-8")
    for args in (["schtasks", "/Create", "/F", "/TN", TASK, "/SC", "ONCE", "/ST", "00:00", "/RU", "SYSTEM",
                  "/RL", "HIGHEST", "/TR", f'"{bat}"'],
                 ["schtasks", "/Run", "/TN", TASK]):
        r = subprocess.run(args, capture_output=True, text=True, encoding="mbcs", errors="replace", check=False)
        if r.returncode:
            raise RuntimeError("Bakım görevi başlatılamadı (uygulama Windows servisi olarak mı çalışıyor?): "
                               + (r.stderr or r.stdout).strip())
