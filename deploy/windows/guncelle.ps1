# Sahadaki kurulumu günceller. Kökteki guncelle.cmd yönetici olarak çağırır.
#   guncelle.cmd               → kurulum git klonuysa (.git var) internetten git pull; değilse
#                                kurulum klasöründeki ya da USB bellekteki en yeni plaka-guncelleme-*.zip (internet gerekmez)
#   guncelle.cmd -Zip D:\x.zip → belirli bir zip
#   guncelle.cmd -GeriAl       → bir önceki sürüme dön
#   -YedekGeriYukle <ad>       → dataackups\<ad> veritabanı yedeğini geri yükler (önce mevcut DB'nin yedeği alınır)
#   -Arayuz                    → web arayüzünden başlatıldı: çıktı data\logs\guncelleme.log'a, sonuç data\guncelleme-durum.json'a
# Dokunulmayanlar: data\ (veritabanı, fotoğraflar, ayarlar), backend\config.yaml, backend\.venv (sadece paket güncellenir).
# Adımlar: servis durur → veritabanı yedeklenir → eski kod onceki-surum\'e alınır → yeni kod kopyalanır →
#   Python paketleri wheels'ten kurulur → servis başlar (şema güncellemeleri uygulanır) → açılmazsa otomatik
#   eski koda VE güncelleme öncesi veritabanı yedeğine dönülür.
param([string]$Zip = "", [switch]$GeriAl, [string]$YedekGeriYukle = "", [switch]$Arayuz,
      [string]$Servis = "PlakaBariyer", [int]$Port = 8585)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path "$PSScriptRoot\..\..").Path
$Python = Join-Path $Root "backend\.venv\Scripts\python.exe"
$Onceki = Join-Path $Root "onceki-surum"
$Data = Join-Path $Root "data"
$script:Yedek = $null      # bu çalıştırmada alınan yedek klasörü (hata olursa geri yüklenir)
$script:Sonuc = ""
if ($Arayuz) { Start-Transcript -Path (Join-Path $Data "logs\guncelleme.log") -Force | Out-Null }
# Kod klasörleri birebir aynalanır (silinen dosyalar da silinsin); diğer dosyalar üzerine yazılır
$Ayna = @("backend\app", "frontend\dist", "installers\wheels")

function Get-Surum($dir) { $f = Join-Path $dir "SURUM.txt"; if (Test-Path $f) { (Get-Content $f -TotalCount 1).Trim() } else { "bilinmiyor" } }

function Invoke-Git {   # safe.directory: klonu açan kullanıcıyla yönetici farklı görünürse git reddetmesin
    $out = & git -c "safe.directory=$($Root -replace '\\', '/')" -C $Root @args
    if ($LASTEXITCODE) { throw "git $($args -join ' ') başarısız" }
    $out
}

function Backup-Db($etiket = "guncelleme") {
    Write-Host "Veritabanı yedekleniyor..." -ForegroundColor Cyan
    Push-Location (Join-Path $Root "backend"); $env:PYTHONUTF8 = "1"
    $out = & $Python -m app.tools.backup --etiket $etiket
    Pop-Location
    if ($LASTEXITCODE) { throw "Yedek alınamadı, işlem yapılmadı" }
    $out | Out-Host
    $script:Yedek = ($out | Select-String "^Yedek: (.+)$").Matches[0].Groups[1].Value.Trim()
}

function Restore-Db($dir) {   # uygulama dururken: veritabanı + kapı ayarları yedekteki haline döner
    if (-not (Test-Path (Join-Path $dir "plaka.db"))) { throw "Yedekte plaka.db yok: $dir" }
    Write-Host "Veritabanı geri yükleniyor: $(Split-Path $dir -Leaf)" -ForegroundColor Cyan
    Remove-Item (Join-Path $Data "plaka.db-wal"), (Join-Path $Data "plaka.db-shm") -ErrorAction SilentlyContinue
    Copy-Item (Join-Path $dir "plaka.db") (Join-Path $Data "plaka.db") -Force
    if (Test-Path (Join-Path $dir "runtime.json")) { Copy-Item (Join-Path $dir "runtime.json") (Join-Path $Data "runtime.json") -Force }
}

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
    # installers\wheels varsa (zip kurulumu) internetsiz, yoksa (git klonu) internetten
    $wheels = Join-Path $Root "installers\wheels"
    $pipSrc = $(if (Test-Path $wheels) { @("--no-index", "--find-links", $wheels) } else { @() })
    Write-Host "Python paketleri$(if ($pipSrc) { ' (internetsiz)' })..." -ForegroundColor Cyan
    $extras = $(if (Test-Path (Join-Path $Root "data\models")) { "[alpr,usb-relay]" } else { "[usb-relay]" })
    & $Python -m pip install -q @pipSrc -e "$(Join-Path $Root 'backend')$extras"
    if ($LASTEXITCODE) { throw "Python paketleri kurulamadı" }
}

try {
    if (-not (Test-Path $Python)) { throw "Kurulum bulunamadı ($Python). Önce kurulum.cmd ile kurun." }
    $eski = Get-Surum $Root

    if ($YedekGeriYukle) {
        $dir = Join-Path $Data "backups\$YedekGeriYukle"
        if ($YedekGeriYukle -notmatch '^[\w-]+$' -or -not (Test-Path (Join-Path $dir "plaka.db"))) { throw "Yedek bulunamadı: $YedekGeriYukle" }
        $servisVar = Stop-Uygulama
        Backup-Db "geri-yukleme-oncesi"
        try {
            Restore-Db $dir
            if (-not (Start-Uygulama $servisVar)) { throw "Uygulama geri yüklenen veritabanıyla açılmadı" }
        }
        catch {
            Write-Host "$_ — geri yükleme öncesi veritabanına dönülüyor..." -ForegroundColor Red
            try { Stop-Uygulama | Out-Null } catch {}
            Restore-Db $script:Yedek
            if (Start-Uygulama $servisVar) { throw "Yedek geri yüklenemedi, veritabanı eski halinde. Günlük: data\logs" }
            throw "Geri dönüş de açılmadı! Günlük: data\logs"
        }
        $script:Sonuc = "Yedek geri yüklendi: $YedekGeriYukle (önceki hali: $(Split-Path $script:Yedek -Leaf))"
        Write-Host $script:Sonuc -ForegroundColor Green
        return
    }

    if ($GeriAl) {
        if (-not (Test-Path $Onceki)) { throw "Geri alınacak önceki sürüm yok ($Onceki). Git kurulumunda: git log ile commit'i bulun, git reset --hard <commit>, servisi yeniden başlatın" }
        $servisVar = Stop-Uygulama
        Copy-Kod $Onceki $Root
        Install-Paketler
        if (-not (Start-Uygulama $servisVar)) { throw "Önceki sürüm de açılmadı. Günlük: data\logs" }
        $script:Sonuc = "Önceki sürüme dönüldü: $eski → $(Get-Surum $Root)"
        Write-Host $script:Sonuc -ForegroundColor Green
        return
    }

    if (-not $Zip -and (Test-Path (Join-Path $Root ".git"))) {   # git klonu: internetten çek
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "git bulunamadı (winget install Git.Git)" }
        # Geri dönüş reset --hard ile yapıldığından izlenen dosyada yerel değişiklik olmamalı (data\ ve config.yaml izlenmez)
        if (Invoke-Git status --porcelain --untracked-files=no) { throw "Kurulum klasöründe elle değiştirilmiş dosyalar var (git status). Güncelleme yapılmadı." }
        Write-Host "Güncellemeler kontrol ediliyor (git fetch)..." -ForegroundColor Cyan
        Invoke-Git fetch -q
        $eskiC = Invoke-Git rev-parse --short HEAD
        $yeniC = Invoke-Git rev-parse --short "@{u}"
        if ($eskiC -eq $yeniC) { $script:Sonuc = "Zaten güncel ($eskiC)."; Write-Host $script:Sonuc -ForegroundColor Green; return }
        Invoke-Git log --oneline "HEAD..@{u}" | Out-Host

        $servisVar = Stop-Uygulama
        Backup-Db
        try {
            Invoke-Git merge -q --ff-only "@{u}"
            Install-Paketler
            if (-not (Start-Uygulama $servisVar)) { throw "Yeni sürüm açılmadı" }
        }
        catch {
            Write-Host "$_ — eski sürüme ($eskiC) dönülüyor..." -ForegroundColor Red
            try { Stop-Uygulama | Out-Null } catch {}
            Invoke-Git reset -q --hard $eskiC
            if ($script:Yedek) { Restore-Db $script:Yedek }
            Install-Paketler
            if (Start-Uygulama $servisVar) { throw "Güncelleme yapılmadı, eski sürüm ($eskiC) yerinde. Günlük: data\logs" }
            throw "Geri alma da açılmadı! Günlük: data\logs"
        }
        $script:Sonuc = "Güncelleme tamam: $eskiC → $yeniC"
        Write-Host $script:Sonuc -ForegroundColor Green
        return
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
    Backup-Db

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
        if ($script:Yedek) { Restore-Db $script:Yedek }
        Install-Paketler
        if (Start-Uygulama $servisVar) { throw "Güncelleme yapılmadı, eski sürüm ($eski) yerinde. Günlük: data\logs" }
        throw "Geri alma da açılmadı! Günlük: data\logs"
    }
    Remove-Item $tmp -Recurse -Force
    $script:Sonuc = "Güncelleme tamam: $eski → $yeni"
    Write-Host $script:Sonuc -ForegroundColor Green
}
catch {
    $script:Hata = "$_"
    Write-Host "HATA: $_" -ForegroundColor Red
}
finally {
    if ($Arayuz) {
        @{ durum = $(if ($script:Hata) { "hata" } else { "tamam" }); mesaj = $(if ($script:Hata) { $script:Hata } else { $script:Sonuc })
           zaman = (Get-Date).ToString("s"); surum = (Get-Surum $Root)
           islem = $(if ($YedekGeriYukle) { "geri-yukleme" } elseif ($GeriAl) { "geri-al" } else { "guncelleme" }) } |
            ConvertTo-Json | Set-Content (Join-Path $Data "guncelleme-durum.json") -Encoding UTF8
        Stop-Transcript | Out-Null
    }
}
if ($script:Hata) { exit 1 }
