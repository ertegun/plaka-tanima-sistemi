# Kurulum dosyalarını resmi sitelerden bu klasöre indirir.
#   - Python 3.13 (64 bit)            python.org
#   - Node.js LTS (64 bit, .msi)      nodejs.org
#   - Visual C++ Runtime (x64)        Microsoft (onnxruntime ve OpenCV için gerekli)
#   - NSSM (Windows servisi)          nssm.cc, SHA256 doğrulanır
#   - Python paketleri → wheels\      PyPI (sahadaki Python sürümü için)
#   - ALPR modelleri → models\        ve derlenmiş arayüz (frontend\dist)
# Kullanım:  powershell -ExecutionPolicy Bypass -File installers\indir.ps1
# İnternetsiz saha için zip paketlerini deploy\windows\paket-yap.ps1 hazırlar (bu scripti kendisi çalıştırır).
param([string]$PythonSeries = "3.13", [switch]$Force)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest'i çok hızlandırır
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Dir = $PSScriptRoot
# Eski Windows 10'daki curl 7.55 --retry-all-errors'u tanımıyor (7.71+); yoksa onsuz dener
$RetryAll = @(if ((& curl.exe --help all 2>$null) -match "retry-all-errors") { "--retry-all-errors" })

function Get-File($url, $name) {
    $out = Join-Path $Dir $name
    if ((Test-Path $out) -and -not $Force) { Write-Host "  zaten var: $name" -ForegroundColor DarkGray; return $out }
    Write-Host "  indiriliyor: $url"
    # curl.exe (Windows 10+ içinde gelir): nssm.cc gibi ara ara 503 dönen sunucularda yeniden dener
    & curl.exe -fsSL --retry 6 @RetryAll --retry-delay 5 -o "$out.part" $url
    if ($LASTEXITCODE) { Remove-Item "$out.part" -Force -ErrorAction SilentlyContinue; throw "İndirilemedi: $url (curl $LASTEXITCODE)" }
    Move-Item "$out.part" $out -Force
    return $out
}

function Assert-Signed($path, $publisherLike) {
    $sig = Get-AuthenticodeSignature $path
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notlike "*$publisherLike*") {
        Remove-Item $path -Force
        throw "İmza doğrulanamadı: $path ($($sig.Status), $($sig.SignerCertificate.Subject))"
    }
    Write-Host "  imza geçerli: $($sig.SignerCertificate.Subject.Split(',')[0])" -ForegroundColor DarkGreen
}

# Eski sürümleri temizle (aynı türden yalnızca en yenisi kalsın)
function Remove-Old($pattern, $keep) {
    Get-ChildItem $Dir -Filter $pattern | Where-Object { $_.Name -ne $keep } | Remove-Item -Force
}

# ---------- Python ----------
Write-Host "Python $PythonSeries" -ForegroundColor Cyan
$listing = (Invoke-WebRequest "https://www.python.org/ftp/python/" -UseBasicParsing).Content
$esc = [regex]::Escape($PythonSeries)
$versions = [regex]::Matches($listing, "href=""($esc\.\d+)/""") | ForEach-Object { $_.Groups[1].Value } |
    Sort-Object { [version]$_ } -Descending
$pyFile = $null
foreach ($v in $versions) {
    $name = "python-$v-amd64.exe"
    try { Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$v/$name" -Method Head -UseBasicParsing | Out-Null }
    catch { continue }   # bu sürümün Windows kurulum dosyası yok (sadece kaynak kod sürümü)
    $pyFile = Get-File "https://www.python.org/ftp/python/$v/$name" $name   # indirme hatası yutulmasın
    Remove-Old "python-*-amd64.exe" $name
    break
}
if (-not $pyFile) { throw "Python $PythonSeries için Windows kurulum dosyası bulunamadı" }
Assert-Signed $pyFile "Python Software Foundation"

# ---------- Node.js LTS ----------
Write-Host "Node.js LTS" -ForegroundColor Cyan
$idx = Invoke-RestMethod "https://nodejs.org/dist/index.json"
$lts = $idx | Where-Object { $_.lts -and ($_.files -contains "win-x64-msi") } | Select-Object -First 1
$nodeName = "node-$($lts.version)-x64.msi"
$nodeFile = Get-File "https://nodejs.org/dist/$($lts.version)/$nodeName" $nodeName
Remove-Old "node-*-x64.msi" $nodeName
$sums = (Invoke-WebRequest "https://nodejs.org/dist/$($lts.version)/SHASUMS256.txt" -UseBasicParsing).Content
$expected = ($sums -split "`n" | Where-Object { $_ -match [regex]::Escape($nodeName) }) -split "\s+" | Select-Object -First 1
$actual = (Get-FileHash $nodeFile -Algorithm SHA256).Hash.ToLower()
if ($expected -ne $actual) { Remove-Item $nodeFile -Force; throw "Node.js SHA256 uyuşmadı" }
Write-Host "  SHA256 doğrulandı ($($lts.lts) $($lts.version))" -ForegroundColor DarkGreen

# ---------- Visual C++ Runtime ----------
Write-Host "Visual C++ Runtime (x64)" -ForegroundColor Cyan
$vcFile = Get-File "https://aka.ms/vs/17/release/vc_redist.x64.exe" "vc_redist.x64.exe"
Assert-Signed $vcFile "Microsoft Corporation"

$pyVer = [regex]::Match((Split-Path $pyFile -Leaf), "python-(.+)-amd64").Groups[1].Value

# ---------- NSSM (Windows servisi) ----------
# Adres ve SHA256 winget deposundaki NSSM.NSSM manifestinden (2.24-101-g897c7ad)
Write-Host "NSSM" -ForegroundColor Cyan
if (-not (Test-Path (Join-Path $Dir "nssm.exe")) -or $Force) {
    $zip = Get-File "https://nssm.cc/ci/nssm-2.24-101-g897c7ad.zip" "nssm.zip"
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne "99F5045FFFBFFB745D67FE3A065A953C4A3D9C253B868892D9B685B0EE7D07B8") {
        Remove-Item $zip -Force; throw "NSSM SHA256 uyuşmadı"
    }
    $tmp = Join-Path $Dir "nssm-tmp"
    Expand-Archive $zip $tmp -Force
    Copy-Item (Get-ChildItem $tmp -Recurse -Filter nssm.exe | Where-Object { $_.FullName -like "*win64*" } | Select-Object -First 1).FullName (Join-Path $Dir "nssm.exe")
    Remove-Item $tmp, $zip -Recurse -Force
}
Write-Host "  nssm.exe hazır" -ForegroundColor DarkGreen

# ---------- Python paketleri (internetsiz pip kurulumu için) ----------
# Hedef: installers'daki Python sürümü (sahadaki PC) + 64 bit Windows. Bu PC'deki Python'un sürümü önemli değil.
Write-Host "Python paketleri (wheels, Python $PythonSeries)" -ForegroundColor Cyan
$Root = Resolve-Path "$Dir\.."
$venvPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
$hostPy = $(if (Test-Path $venvPy) { $venvPy } else { (Get-Command python -ErrorAction Stop).Source })
$req = Join-Path $env:TEMP "plaka-req.txt"
& $hostPy -c "import tomllib,sys; p=tomllib.load(open(sys.argv[1],'rb'))['project']; o=p['optional-dependencies']; print('\n'.join(p['dependencies']+o['alpr']+o['usb-relay']+['setuptools>=61','wheel','pip']))" (Join-Path $Root "backend\pyproject.toml") | Set-Content $req -Encoding ASCII
& $hostPy -m pip download -q -r $req -d (Join-Path $Dir "wheels") --python-version $PythonSeries --platform win_amd64 --only-binary=:all:
if ($LASTEXITCODE) { throw "Python paketleri indirilemedi" }
Write-Host "  $((Get-ChildItem (Join-Path $Dir 'wheels')).Count) paket" -ForegroundColor DarkGreen

# ---------- ALPR modelleri ----------
Write-Host "ALPR modelleri" -ForegroundColor Cyan
if (Test-Path $venvPy) {
    Push-Location (Join-Path $Root "backend")
    & $venvPy -c "import sys; from pathlib import Path; from app.core.config import load_settings; from app.vision.alpr import make_recognizer; s = load_settings(); print('  ', make_recognizer(s.alpr, Path(sys.argv[1])).name)" (Join-Path $Dir "models")
    Pop-Location
    if ($LASTEXITCODE) { throw "ALPR modelleri indirilemedi" }
} else { Write-Host "  atlandı: önce bu PC'de deploy\windows\install.ps1 çalıştırın" -ForegroundColor Yellow }

# ---------- Derlenmiş arayüz ----------
# Sahada Node.js/npm gerekmesin diye frontend\dist burada derlenir ve pakete girer.
Write-Host "Arayüz (frontend\dist)" -ForegroundColor Cyan
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location (Join-Path $Root "frontend")
    if (-not (Test-Path "node_modules")) { & cmd /c "npm ci --no-audit --no-fund" }
    & cmd /c "npm run build"
    Pop-Location
    if ($LASTEXITCODE) { throw "Arayüz derlenemedi" }
} else { Write-Host "  atlandı: npm yok" -ForegroundColor Yellow }
@"
İndirme tarihi : $(Get-Date -Format "yyyy-MM-dd HH:mm")
Python         : $pyVer  ($(Split-Path $pyFile -Leaf))
Node.js        : $($lts.version) LTS '$($lts.lts)'  ($nodeName)
VC++ Runtime   : vc_redist.x64.exe
NSSM           : 2.24-101-g897c7ad (nssm.exe)
Python paketleri: wheels\ (Python $PythonSeries, win_amd64)
ALPR modelleri : models\
"@ | Set-Content (Join-Path $Dir "surumler.txt") -Encoding UTF8

Write-Host ""
Write-Host "Tamam. Dosyalar: $Dir" -ForegroundColor Green
Get-Content (Join-Path $Dir "surumler.txt")
