# Kurulum dosyalarını resmi sitelerden bu klasöre indirir.
#   - Python 3.13 (64 bit)            python.org
#   - Node.js LTS (64 bit, .msi)      nodejs.org
#   - Visual C++ Runtime (x64)        Microsoft (onnxruntime ve OpenCV için gerekli)
# Kullanım:  powershell -ExecutionPolicy Bypass -File installers\indir.ps1
# İnternetsiz bir bilgisayara kurulum yapacaksanız bu scripti internetli bir bilgisayarda çalıştırıp
# klasörü kopyalayın.
param([string]$PythonSeries = "3.13", [switch]$Force)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest'i çok hızlandırır
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Dir = $PSScriptRoot

function Get-File($url, $name) {
    $out = Join-Path $Dir $name
    if ((Test-Path $out) -and -not $Force) { Write-Host "  zaten var: $name" -ForegroundColor DarkGray; return $out }
    Write-Host "  indiriliyor: $url"
    Invoke-WebRequest -Uri $url -OutFile "$out.part" -UseBasicParsing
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
    try {
        Invoke-WebRequest -Uri "https://www.python.org/ftp/python/$v/$name" -Method Head -UseBasicParsing | Out-Null
        $pyFile = Get-File "https://www.python.org/ftp/python/$v/$name" $name
        Remove-Old "python-*-amd64.exe" $name
        break
    } catch { continue }   # bu sürümün Windows kurulum dosyası yok (sadece kaynak kod sürümü)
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
@"
İndirme tarihi : $(Get-Date -Format "yyyy-MM-dd HH:mm")
Python         : $pyVer  ($(Split-Path $pyFile -Leaf))
Node.js        : $($lts.version) LTS '$($lts.lts)'  ($nodeName)
VC++ Runtime   : vc_redist.x64.exe
"@ | Set-Content (Join-Path $Dir "surumler.txt") -Encoding UTF8

Write-Host ""
Write-Host "Tamam. Dosyalar: $Dir" -ForegroundColor Green
Get-Content (Join-Path $Dir "surumler.txt")
