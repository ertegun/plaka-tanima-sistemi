# Sahadaki kurulumu güncelleme zip'iyle günceller (internet gerekmez). Kökteki guncelle.cmd yönetici olarak çağırır.
#   guncelle.cmd               → kurulum klasöründeki ya da USB bellekteki en yeni plaka-guncelleme-*.zip
#   guncelle.cmd -Zip D:\x.zip → belirli bir zip
#   guncelle.cmd -GeriAl       → bir önceki sürüme dön
# Dokunulmayanlar: data\ (veritabanı, fotoğraflar, ayarlar), backend\config.yaml, backend\.venv (sadece paket güncellenir).
# Adımlar: servis durur → veritabanı yedeklenir → eski kod onceki-surum\'e alınır → yeni kod kopyalanır →
#   Python paketleri wheels'ten kurulur → servis başlar → açılmazsa otomatik eski sürüme dönülür.
param([string]$Zip = "", [switch]$GeriAl, [string]$Servis = "PlakaBariyer", [int]$Port = 8585)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$Onceki = Join-Path $Root "onceki-surum"
# Kod klasörleri birebir aynalanır (silinen dosyalar da silinsin); diğer dosyalar üzerine yazılır
$Ayna = @("backend\app", "frontend\dist", "installers\wheels")

function Get-Surum($dir) { $f = Join-Path $dir "SURUM.txt"; if (Test-Path $f) { (Get-Content $f -TotalCount 1).Trim() } else { "bilinmiyor" } }

function Copy-Kod($from, $to, [switch]$Hepsi) {
    foreach ($d in $Ayna) {
        if (Test-Path (Join-Path $from $d)) {
            robocopy (Join-Path $from $d) (Join-Path $to $d) /MIR /NFL /NDL /NJH /NJS /NP /XD __pycache__ | Out-Null
            if ($LASTEXITCODE -ge 8) { throw "robocopy $d hata kodu $LASTEXITCODE" }
        }
    }
    if ($Hepsi) {   # geri kalan her şey (deploy, docs, pyproject.toml...), ayna klasörleri ve korunanlar hariç
        $xd = @(".venv", "data", "onceki-surum") + ($Ayna | ForEach-Object { Join-Path $from $_ })
        robocopy $from $to /E /NFL /NDL /NJH /NJS /NP /XD @xd /XF config.yaml config.h plaka-guncelleme-*.zip | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "robocopy hata kodu $LASTEXITCODE" }
    } else {
        foreach ($f in "backend\pyproject.toml", "SURUM.txt") {
            if (Test-Path (Join-Path $from $f)) { Copy-Item (Join-Path $from $f) (Join-Path $to $f) -Force }
        }
    }
}

function Stop-Uygulama {
    $s = Get-Service $Servis -ErrorAction SilentlyContinue
    $calisiyordu = $s -and $s.Status -eq "Running"
    if ($calisiyordu) { Write-Host "Servis durduruluyor..." -ForegroundColor Cyan; Stop-Service $Servis; (Get-Service $Servis).WaitForStatus("Stopped", "00:00:30") }
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "Uygulama hâlâ çalışıyor (port $Port). run.ps1 penceresini kapatıp tekrar deneyin."
    }
    return [bool]$s
}

function Start-Uygulama([bool]$servisVar) {
    if (-not $servisVar) { Write-Host "Windows servisi kurulu değil: uygulamayı deploy\windows\run.ps1 ile başlatın." -ForegroundColor Yellow; return $true }
    Write-Host "Servis başlatılıyor..." -ForegroundColor Cyan
    Start-Service $Servis
    for ($i = 0; $i -lt 60; $i++) {   # ALPR modelleri yüklenene kadar bekle (en fazla ~2 dk)
        Start-Sleep 2
        try { if ((Invoke-WebRequest "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200) { return $true } } catch {}
    }
    return $false
}

function Install-Paketler {
    Write-Host "Python paketleri (internetsiz)..." -ForegroundColor Cyan
    $extras = $(if (Test-Path (Join-Path $Root "data\models")) { "[alpr,usb-relay]" } else { "[usb-relay]" })
    & $Python -m pip install -q --no-index --find-links (Join-Path $Root "installers\wheels") -e "$(Join-Path $Root 'backend')$extras"
    if ($LASTEXITCODE) { throw "Python paketleri kurulamadı" }
}

try {
    if (-not (Test-Path $Python)) { throw "Kurulum bulunamadı ($Python). Önce kurulum.cmd ile kurun." }
    $eski = Get-Surum $Root

    if ($GeriAl) {
        if (-not (Test-Path $Onceki)) { throw "Geri alınacak önceki sürüm yok ($Onceki)" }
        $servisVar = Stop-Uygulama
        Copy-Kod $Onceki $Root
        Install-Paketler
        if (-not (Start-Uygulama $servisVar)) { throw "Önceki sürüm de açılmadı. Günlük: data\logs" }
        Write-Host "Geri alındı: $eski → $(Get-Surum $Root)" -ForegroundColor Green
        exit 0
    }

    if (-not $Zip) {   # kurulum klasörü ve takılı USB belleklerde en yeni güncelleme zip'i
        $yerler = @($Root) + @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=2" | ForEach-Object { $_.DeviceID + "\" })
        $Zip = $yerler | ForEach-Object { Get-ChildItem $_ -Filter "plaka-guncelleme-*.zip" -ErrorAction SilentlyContinue } |
            Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty FullName
        if (-not $Zip) { throw "plaka-guncelleme-*.zip bulunamadı. Zip'i $Root klasörüne kopyalayın." }
    }
    Write-Host "Güncelleme: $Zip" -ForegroundColor Cyan

    $tmp = Join-Path $env:TEMP "plaka-guncelleme"
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Path $tmp | Out-Null
    & tar.exe -xf $Zip -C $tmp
    if ($LASTEXITCODE -or -not (Test-Path (Join-Path $tmp "backend\app\main.py"))) { throw "Zip bozuk ya da güncelleme paketi değil" }
    $yeni = Get-Surum $tmp
    Write-Host "Sürüm: $eski → $yeni"

    $servisVar = Stop-Uygulama
    Write-Host "Veritabanı yedekleniyor..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "backend"); $env:PYTHONUTF8 = "1"
    & $Python -m app.tools.backup | Out-Host
    Pop-Location
    if ($LASTEXITCODE) { throw "Yedek alınamadı, güncelleme yapılmadı" }

    Write-Host "Eski sürüm saklanıyor: onceki-surum\" -ForegroundColor Cyan
    Copy-Kod $Root $Onceki
    try {   # buradan sonraki her hata (kopyalama, paket kurulumu, açılmama) eski sürüme döndürür
        Write-Host "Yeni sürüm kopyalanıyor..." -ForegroundColor Cyan
        Copy-Kod $tmp $Root -Hepsi
        Install-Paketler
        if (-not (Start-Uygulama $servisVar)) { throw "Yeni sürüm açılmadı" }
    }
    catch {
        Write-Host "$_ — eski sürüme dönülüyor..." -ForegroundColor Red
        try { Stop-Uygulama | Out-Null } catch {}
        Copy-Kod $Onceki $Root
        Install-Paketler
        if (Start-Uygulama $servisVar) { throw "Güncelleme yapılmadı, eski sürüm ($eski) yerinde. Günlük: data\logs" }
        throw "Geri alma da açılmadı! Günlük: data\logs"
    }
    Remove-Item $tmp -Recurse -Force
    Write-Host "Güncelleme tamam: $eski → $yeni" -ForegroundColor Green
}
catch {
    Write-Host "HATA: $_" -ForegroundColor Red
    exit 1
}
