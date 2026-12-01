# Uygulamayı ön planda çalıştırır (test için). Durdurmak: Ctrl+C
$ErrorActionPreference = "Stop"
$Backend = Resolve-Path "$PSScriptRoot\..\..\backend"
Set-Location $Backend
$env:PYTHONUTF8 = "1"
& .\.venv\Scripts\python.exe -m app --browser   # hazır olunca adresleri yazar ve tarayıcıyı açar
