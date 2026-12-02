# Sahaya götürülecek zip'i hazırlar (internetli geliştirme PC'sinde çalıştırın).
#   Güncelleme (varsayılan): kod + derlenmiş arayüz + Python paketleri  → sahada guncelle.cmd
#   -Hafif                 : Python paketleri olmadan (birkaç MB). pyproject.toml'daki bağımlılıklar değişmediyse yeterli;
#                            değiştiyse sahada paket kurulumu başarısız olur ve guncelle.cmd eski sürüme döner.
#   -Tam                   : + Python/Node/VC++ kurulum dosyaları, ALPR modelleri, NSSM → sahada ilk kurulum (kurulum.cmd)
#   -Yayinla               : güncelleme zip'ini GitHub Release olarak yayınlar (gh CLI); sahada arayüzden "İnternetten güncelle"
#                            ve internetsiz sahalar için Releases sayfasından indirilip "Zip yükle"
# Kullanım: powershell -ExecutionPolicy Bypass -File deploy\windows\paket-yap.ps1 [-Tam | -Hafif] [-Hedef E:\] [-IndirmeYok] [-Yayinla]
# Çıktı: paketler\plaka-guncelleme-<sürüm>.zip  (veya plaka-kurulum-<sürüm>.zip)
# Zip'e asla girmeyenler: data\ (veritabanı, fotoğraflar), backend\config.yaml ve config.h (gizli anahtarlar),
#   .venv, node_modules (bilgisayara özgü).
param([switch]$Tam, [switch]$Hafif, [string]$Hedef = "", [switch]$IndirmeYok, [switch]$Yayinla)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
if ($Tam -and $Hafif) { throw "-Tam ve -Hafif birlikte kullanılamaz" }
$tur = $(if ($Tam) { "kurulum" } else { "guncelleme" })
if ($Hafif) { $IndirmeYok = $true }
if ($Yayinla -and ($Tam -or $Hafif)) { throw "-Yayinla sadece tam güncelleme paketiyle (Python paketleri dahil) kullanılır" }

if (-not $IndirmeYok) {   # Python paketleri, modeller, NSSM: eksik/yeni olanları indirir (bağımlılık değiştiyse şart)
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "installers\indir.ps1")
    if ($LASTEXITCODE) { throw "installers\indir.ps1 başarısız" }
}
Write-Host "Arayüz derleniyor..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "frontend")
& cmd /c "npm run build >nul"
Pop-Location
if ($LASTEXITCODE) { throw "Arayüz derlenemedi" }
foreach ($need in @("frontend\dist\index.html") + $(if ($Tam) { @("installers\wheels", "installers\models", "installers\nssm.exe") } elseif (-not $Hafif) { @("installers\wheels") } else { @() })) {
    if (-not (Test-Path (Join-Path $Root $need))) { throw "Eksik: $need — installers\indir.ps1 çalıştırın" }
}

# Sürüm: git commit + tarih; commitlenmemiş değişiklik varsa işaretlenir
Push-Location $Root
$commit = (git rev-parse --short HEAD).Trim()
$kirli = $(if (git status --porcelain --untracked-files=no) { "+degisiklik" } else { "" })
# git'in bilmediği (izlenmeyen, yoksayılmayan) dosyalar pakete girmez: ör. sahadan getirilen pts.xlsx
$yabanci = @(git ls-files --others --exclude-standard | ForEach-Object { Join-Path $Root $_.Replace('/', '\') })
Pop-Location
$surum = "$(Get-Date -Format 'yyyyMMdd-HHmm')-$commit$kirli"

$stage = Join-Path $env:TEMP "plaka-paket-$surum"
Remove-Item $stage -Recurse -Force -ErrorAction SilentlyContinue
$xd = @(".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".pio", ".claude", "*.egg-info",
        (Join-Path $Root "data"), (Join-Path $Root "paketler"))
$xf = @("config.yaml", "config.h", "*.part") + $yabanci
if (-not $Tam) { $xd += Join-Path $Root "installers\models"; $xf += "*.exe", "*.msi" }
if ($Hafif) { $xd += Join-Path $Root "installers\wheels" }
robocopy $Root $stage /E /NFL /NDL /NJH /NJS /NP /XD @xd /XF @xf | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy hata kodu $LASTEXITCODE" }
New-Item -ItemType Directory -Force -Path (Join-Path $stage "data") | Out-Null
"$surum" | Set-Content (Join-Path $stage "SURUM.txt") -Encoding ASCII

$outDir = Join-Path $Root "paketler"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
# Tarih adın başında: guncelle.cmd ada göre sıralayıp en yenisini seçer
$zip = Join-Path $outDir "plaka-$tur-$surum$(if ($Hafif) { '-hafif' }).zip"
Write-Host "Zip'leniyor..." -ForegroundColor Cyan
& tar.exe -a -cf $zip -C $stage .
if ($LASTEXITCODE) { throw "zip oluşturulamadı" }
Remove-Item $stage -Recurse -Force
if ($Hedef) { Copy-Item $zip $Hedef -Force; $zip = Join-Path $Hedef (Split-Path $zip -Leaf) }

Write-Host ("Hazır ({0} MB): {1}" -f [math]::Round((Get-Item $zip).Length / 1MB), $zip) -ForegroundColor Green
if ($kirli) { Write-Host "Uyarı: commitlenmemiş değişiklikler pakete girdi." -ForegroundColor Yellow }
if ($Yayinla) {
    if ($kirli) { throw "Commitlenmemiş değişiklik var: yayınlamadan önce commit + push yapın" }
    Write-Host "GitHub Release yayınlanıyor: $surum" -ForegroundColor Cyan
    & gh release create "v$surum" $zip --target $commit --title "Sürüm $surum" --notes "Sahada: Güncelleme ve Yedek → İnternetten güncelle, ya da bu zip'i indirip Zip yükle."
    if ($LASTEXITCODE) { throw "gh release create başarısız (gh auth login yapıldı mı, commit push edildi mi?)" }
}
if ($Tam) { Write-Host "Sahada: zip'i C:\plaka-tanima-sistemi klasörüne açın, kurulum.cmd'yi çalıştırın." }
else { Write-Host "Sahada: zip'i C:\plaka-tanima-sistemi klasörüne kopyalayın (açmayın), guncelle.cmd'yi çalıştırın." }
