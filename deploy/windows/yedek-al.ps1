# Eğitim/yedek için veritabanı + fotoğrafların tutarlı kopyasını alır (uygulama çalışırken de güvenli).
# Kullanım: sağ tık → "PowerShell ile çalıştır"   veya
#           powershell -ExecutionPolicy Bypass -File deploy\windows\yedek-al.ps1 [-Hedef E:\] [-NoPause]
# Takılı tek bir USB bellek varsa yedek otomatik olarak oraya da kopyalanır (E:\plaka-yedek\<tarih-saat>).
param([string]$Hedef = "", [switch]$NoPause)
$ErrorActionPreference = "Stop"
$Backend = Resolve-Path "$PSScriptRoot\..\..\backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"

try {
    if (-not (Test-Path $Python)) { throw "Python ortamı yok: önce deploy\windows\install.ps1 çalıştırın." }
    Set-Location $Backend                      # config.yaml buradan okunur
    $env:PYTHONUTF8 = "1"
    Write-Host "Yedek alınıyor (veritabanı + fotoğraflar)..." -ForegroundColor Cyan
    $out = & $Python -m app.tools.backup --with-images
    if ($LASTEXITCODE) { throw "Yedekleme başarısız (çıkış kodu $LASTEXITCODE)" }
    $klasor = ($out | Select-String "^Yedek: (.+)$").Matches[0].Groups[1].Value.Trim()
    Write-Host "Yedek: $klasor" -ForegroundColor Green

    if (-not $Hedef) {
        # Takılı USB bellek (çıkarılabilir sürücü) tek ise onu kullan
        $usb = @(Get-CimInstance Win32_LogicalDisk -Filter "DriveType=2" | Where-Object { $_.Size })
        if ($usb.Count -eq 1) { $Hedef = $usb[0].DeviceID + "\" }
        elseif ($usb.Count -gt 1) { Write-Host "Birden fazla USB bellek takılı; kopyalamak için -Hedef E:\ verin." -ForegroundColor Yellow }
    }
    if ($Hedef) {
        $dst = Join-Path (Join-Path $Hedef "plaka-yedek") (Split-Path $klasor -Leaf)
        New-Item -ItemType Directory -Force -Path $dst | Out-Null
        Copy-Item -Path (Join-Path $klasor "*") -Destination $dst -Recurse -Force
        Write-Host "USB'ye kopyalandı: $dst" -ForegroundColor Green
        $klasor = $dst
    }
    if (-not $NoPause) { Start-Process explorer.exe $klasor }
}
catch {
    Write-Host "HATA: $_" -ForegroundColor Red
    if (-not $NoPause) { Read-Host "Kapatmak için Enter'a basın" | Out-Null }
    exit 1
}
if (-not $NoPause) { Read-Host "Tamam. Kapatmak için Enter'a basın" | Out-Null }
