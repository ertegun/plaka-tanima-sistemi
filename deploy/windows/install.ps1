# Plaka Bariyer — uygulama kurulumu (M7.1). Ön koşullar (Python, Node.js) kurulu olmalı:
#   deploy\windows\on-kosullar.ps1  (veya kökteki kurulum.cmd hepsini sırayla yapar)
# Kullanım:  powershell -ExecutionPolicy Bypass -File deploy\windows\install.ps1
# Seçenekler: -DirectML (Windows GPU hızlandırma)  -NoAlpr (model kurma)  -SkipFrontend
param([switch]$DirectML, [switch]$NoAlpr, [switch]$SkipFrontend)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path "$PSScriptRoot\..\.."
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")

# ---------- Python ortamı ----------
$py = $null
foreach ($cand in @("py -3.13", "py -3.12", "py -3.14", "python")) {
    try {
        $v = & cmd /c "$cand --version 2>nul"
        if ($v -match "Python 3\.(1[2-4])\.") { $py = $cand; break }
    } catch {}
}
if (-not $py) { throw "Python 3.12–3.14 bulunamadı. Önce deploy\windows\on-kosullar.ps1 çalıştırın." }
Write-Host "Python: $py ($v)" -ForegroundColor Cyan

Set-Location $Backend
if (-not (Test-Path ".venv")) { & cmd /c "$py -m venv .venv"; if ($LASTEXITCODE) { throw "venv oluşturulamadı" } }
$python = Join-Path $Backend ".venv\Scripts\python.exe"
# installers\wheels varsa (installers\indir.ps1 ile hazırlanır) internetsiz kur
$wheels = Join-Path $Root "installers\wheels"
$pipSrc = $(if (Test-Path $wheels) { @("--no-index", "--find-links", $wheels) } else { @() })
if ($pipSrc) { Write-Host "İnternetsiz kurulum: $wheels" -ForegroundColor Cyan }
& $python -m pip install --upgrade pip --quiet @pipSrc
$extras = $(if ($NoAlpr) { "[usb-relay]" } elseif ($DirectML) { "[alpr-directml,usb-relay]" } else { "[alpr,usb-relay]" })
Write-Host "Python paketleri kuruluyor..." -ForegroundColor Cyan
& $python -m pip install @pipSrc -e ".$extras"
if ($LASTEXITCODE -ne 0) { throw "Python paket kurulumu başarısız" }

if (-not (Test-Path "config.yaml")) {
    Copy-Item "config.example.yaml" "config.yaml"
    $key = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 40 | ForEach-Object { [char]$_ })
    $tok = -join ((48..57) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
    $txt = [IO.File]::ReadAllText((Join-Path $Backend "config.yaml"))
    $txt = $txt.Replace("DEGISTIR-uzun-rastgele-bir-deger", $key).Replace("DEGISTIR-roletoken", $tok)
    [IO.File]::WriteAllText((Join-Path $Backend "config.yaml"), $txt, (New-Object Text.UTF8Encoding $false))
    Write-Host "config.yaml oluşturuldu. Röle token'ı: $tok  (firmware config.h içine aynısını yazın)" -ForegroundColor Yellow
}

if (-not $NoAlpr) {
    # Paketle gelen modeller (installers\models) varsa indirmek yerine onları kullan
    $pkgModels = Join-Path $Root "installers\models"
    $models = Join-Path $Root "data\models"
    if ((Test-Path $pkgModels) -and -not (Test-Path $models)) {
        New-Item -ItemType Directory -Force -Path (Split-Path $models) | Out-Null
        Copy-Item $pkgModels $models -Recurse
    }
    Write-Host "ALPR modelleri hazırlanıyor (yoksa indirilir)..." -ForegroundColor Cyan
    & $python -c "from app.core.config import load_settings; from app.vision.alpr import make_recognizer; s = load_settings(); r = make_recognizer(s.alpr, s.data_dir / 'models'); print('Model:', r.name)"
}

# ---------- React arayüzü ----------
# Paketle derlenmiş gelmişse (dist var, node_modules yok) sahada derleme gerekmez
if (-not $SkipFrontend -and (Test-Path (Join-Path $Frontend "dist\index.html")) -and -not (Test-Path (Join-Path $Frontend "node_modules"))) {
    Write-Host "Arayüz hazır derlenmiş geldi (frontend\dist), derleme atlandı." -ForegroundColor Cyan
    $SkipFrontend = $true
}
if (-not $SkipFrontend) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "npm bulunamadı. Önce deploy\windows\on-kosullar.ps1 çalıştırın." }
    Set-Location $Frontend
    Write-Host "Arayüz paketleri kuruluyor (npm ci)..." -ForegroundColor Cyan
    & cmd /c "npm ci --no-audit --no-fund"
    if ($LASTEXITCODE -ne 0) { throw "npm ci başarısız" }
    Write-Host "Arayüz derleniyor (npm run build)..." -ForegroundColor Cyan
    & cmd /c "npm run build"
    if ($LASTEXITCODE -ne 0) { throw "Arayüz derlenemedi" }
}

Write-Host ""
Write-Host "Kurulum tamam." -ForegroundColor Green
Write-Host "  1) backend\config.yaml içinde kamera ve röle adreslerini düzenleyin"
Write-Host "  2) Çalıştırma:           deploy\windows\run.ps1   → http://localhost:8585"
Write-Host "  3) Servis olarak kurma:  deploy\windows\install-service.ps1  (Yönetici)"
