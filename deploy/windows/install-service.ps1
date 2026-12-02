# Windows servisi olarak kurar (M7.2) — NSSM kullanır. Yönetici PowerShell'de çalıştırın.
# NSSM yoksa: winget install NSSM.NSSM   veya   choco install nssm
param([string]$Name = "PlakaBariyer")
$ErrorActionPreference = "Stop"
$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Yönetici yetkisi gerekli: PowerShell'e sağ tıklayıp 'Yönetici olarak çalıştır' ile açın, sonra tekrar deneyin."
}
$Backend = Resolve-Path "$PSScriptRoot\..\..\backend"
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Önce deploy\windows\install.ps1 çalıştırın." }

$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
$bundled = Join-Path $PSScriptRoot "..\..\installers\nssm.exe"   # internetsiz paket (installers\indir.ps1)
$nssm = $(if (Test-Path $bundled) { (Resolve-Path $bundled).Path } else { (Get-Command nssm -ErrorAction SilentlyContinue).Source })
if (-not $nssm) {
    # winget yeni kurduysa PATH henüz güncellenmemiş olabilir: bilinen yerlere bak
    $cands = @("$env:LOCALAPPDATA\Microsoft\WinGet\Links\nssm.exe", "$env:ProgramData\chocolatey\bin\nssm.exe") +
        @(Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages", "$env:ProgramFiles\WinGet\Packages" -Recurse -Filter nssm.exe -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -like "*win64*" } | ForEach-Object FullName)
    $nssm = $cands | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
if (-not $nssm) { throw "NSSM bulunamadı. 'winget install NSSM.NSSM' ile kurup bu scripti yeniden çalıştırın." }

$logDir = Join-Path $Backend "..\data\logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# Servis henüz yoksa nssm stderr'e yazar; PS 5.1'de "Stop" altında bu betiği keser
$ErrorActionPreference = "Continue"
& $nssm stop $Name 2>$null | Out-Null
& $nssm remove $Name confirm 2>$null | Out-Null
$ErrorActionPreference = "Stop"
& $nssm install $Name $Python "-m" "app"
if ($LASTEXITCODE) { throw "Servis kurulamadı (nssm install çıkış kodu $LASTEXITCODE)." }
& $nssm set $Name AppDirectory $Backend
& $nssm set $Name AppEnvironmentExtra "PYTHONUTF8=1"
& $nssm set $Name DisplayName "Plaka Bariyer"
& $nssm set $Name Description "Plaka tanıma ve bariyer kontrol servisi"
& $nssm set $Name Start SERVICE_AUTO_START
& $nssm set $Name AppStdout (Join-Path $logDir "service.out.log")
& $nssm set $Name AppStderr (Join-Path $logDir "service.err.log")
& $nssm set $Name AppRotateFiles 1
& $nssm set $Name AppRotateBytes 5000000
& $nssm set $Name AppExit Default Restart
& $nssm set $Name AppRestartDelay 3000
& $nssm start $Name

Write-Host "Servis '$Name' kuruldu ve başlatıldı. Durum: nssm status $Name" -ForegroundColor Green
Write-Host "Kaldırmak için: nssm stop $Name; nssm remove $Name confirm"
