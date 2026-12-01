# Ön koşulları kurar: Python, Node.js, Visual C++ Runtime. YÖNETİCİ olarak çalıştırın.
# Kurulu olanları atlar. Kurulum dosyaları installers\ klasöründen alınır; yoksa önce indirilir.
param([switch]$NoDownload)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path "$PSScriptRoot\..\.."
$Inst = Join-Path $Root "installers"

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) { throw "Bu script Yönetici olarak çalıştırılmalı (sağ tık → Yönetici olarak çalıştır)." }

function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

function Find-Installer($pattern) {
    Get-ChildItem $Inst -Filter $pattern -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
}

function Ensure-Installers {
    $need = @("python-*-amd64.exe", "node-*-x64.msi", "vc_redist.x64.exe") | Where-Object { -not (Find-Installer $_) }
    if ($need -and -not $NoDownload) {
        Write-Host "Eksik kurulum dosyaları indiriliyor..." -ForegroundColor Cyan
        & powershell -ExecutionPolicy Bypass -File (Join-Path $Inst "indir.ps1")
        if ($LASTEXITCODE -ne 0) { throw "İndirme başarısız" }
    }
}

function Test-Python {
    foreach ($cmd in @("py -3.13", "py -3.12", "py -3.14", "python")) {
        try {
            $v = & cmd /c "$cmd --version 2>nul"
            if ($v -match "Python 3\.(1[2-4])\.") { return $v }
        } catch {}
    }
    return $null
}

function Test-Node {
    try { $v = (& node --version) 2>$null; if ($v -match "^v(\d+)\." -and [int]$Matches[1] -ge 20) { return $v } } catch {}
    return $null
}

function Test-VcRedist {
    $k = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" -ErrorAction SilentlyContinue
    if ($k -and $k.Installed -eq 1 -and [version]"$($k.Major).$($k.Minor)" -ge [version]"14.40") { return "v$($k.Version)" }
    return $null
}

$todo = @()
if (-not (Test-VcRedist)) { $todo += "vc" }
if (-not (Test-Python)) { $todo += "python" }
if (-not (Test-Node)) { $todo += "node" }
if ($todo.Count -gt 0) { Ensure-Installers }

# ---------- Visual C++ Runtime ----------
if ($todo -contains "vc") {
    $f = Find-Installer "vc_redist.x64.exe"
    if (-not $f) { throw "installers\vc_redist.x64.exe bulunamadı" }
    Write-Host "Visual C++ Runtime kuruluyor..." -ForegroundColor Cyan
    $p = Start-Process $f.FullName -ArgumentList "/install", "/quiet", "/norestart" -Wait -PassThru
    if ($p.ExitCode -notin 0, 1638, 3010) { throw "VC++ Runtime kurulumu başarısız (kod $($p.ExitCode))" }
}
Write-Host "VC++ Runtime : $(Test-VcRedist)" -ForegroundColor Green

# ---------- Python ----------
if ($todo -contains "python") {
    $f = Find-Installer "python-*-amd64.exe"
    if (-not $f) { throw "installers\python-*-amd64.exe bulunamadı" }
    Write-Host "Python kuruluyor ($($f.Name))..." -ForegroundColor Cyan
    $p = Start-Process $f.FullName -ArgumentList "/quiet", "InstallAllUsers=1", "PrependPath=1", "Include_test=0",
        "Include_launcher=1", "InstallLauncherAllUsers=1" -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "Python kurulumu başarısız (kod $($p.ExitCode))" }
    Update-SessionPath
}
Write-Host "Python       : $(Test-Python)" -ForegroundColor Green

# ---------- Node.js ----------
if ($todo -contains "node") {
    $f = Find-Installer "node-*-x64.msi"
    if (-not $f) { throw "installers\node-*-x64.msi bulunamadı" }
    Write-Host "Node.js kuruluyor ($($f.Name))..." -ForegroundColor Cyan
    $p = Start-Process "msiexec.exe" -ArgumentList "/i", "`"$($f.FullName)`"", "/qn", "/norestart" -Wait -PassThru
    if ($p.ExitCode -notin 0, 3010) { throw "Node.js kurulumu başarısız (kod $($p.ExitCode))" }
    Update-SessionPath
}
Write-Host "Node.js      : $(Test-Node)" -ForegroundColor Green

Write-Host ""
Write-Host "Ön koşullar hazır." -ForegroundColor Green
