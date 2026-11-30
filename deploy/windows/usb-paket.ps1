# İnternetsiz kurulum paketi hazırlar: internetli PC'de çalıştırın, çıkan klasörü sahadaki PC'ye kopyalayıp
# orada kurulum.cmd'yi çalıştırın. Sahada internet gerekmez.
# Kullanım: powershell -ExecutionPolicy Bypass -File deploy\windows\usb-paket.ps1 -Hedef E:\
#   -IndirmeYok : installers\ zaten hazırsa indirme adımını atla
# Pakete girmeyenler: .venv, node_modules (bilgisayara özgü), data\ (bu PC'nin veritabanı/fotoğrafları),
#   backend\config.yaml ve firmware config.h (gizli anahtarlar; sahada kurulum yenisini üretir).
param([Parameter(Mandatory)][string]$Hedef, [switch]$IndirmeYok)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path

if (-not $IndirmeYok) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "installers\indir.ps1")
    if ($LASTEXITCODE) { throw "installers\indir.ps1 başarısız" }
}
foreach ($need in "installers\wheels", "installers\models", "installers\nssm.exe", "frontend\dist\index.html") {
    if (-not (Test-Path (Join-Path $Root $need))) { throw "Eksik: $need — installers\indir.ps1 çalıştırın" }
}

$dst = Join-Path $Hedef "plaka-tanima-sistemi"
Write-Host "Kopyalanıyor: $dst" -ForegroundColor Cyan
robocopy $Root $dst /E /NFL /NDL /NJH /NJS /NP `
    /XD .git .venv node_modules __pycache__ .pytest_cache .ruff_cache .pio .claude *.egg-info (Join-Path $Root "data") `
    /XF config.yaml config.h *.part | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy hata kodu $LASTEXITCODE" }
New-Item -ItemType Directory -Force -Path (Join-Path $dst "data") | Out-Null

$mb = [math]::Round(((Get-ChildItem $dst -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB)
Write-Host "Paket hazır ($mb MB): $dst" -ForegroundColor Green
Write-Host "Sahada: klasörü PC'ye kopyalayın (ör. C:\plaka-tanima-sistemi) ve kurulum.cmd'yi çalıştırın."
