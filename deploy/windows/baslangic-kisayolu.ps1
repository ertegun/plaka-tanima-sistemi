# Bilgisayar açılınca arayüzü (Chrome'da kurulmuş "Plaka Bariyer" uygulaması) tam ekran açar.
# Önce: Chrome'da http://localhost:8585 → adres çubuğundaki "Yükle" simgesi (veya ⋮ → Yayınla, kaydet ve paylaş → Yükle).
# Kullanım: sağ tık → "PowerShell ile çalıştır"   veya
#           powershell -ExecutionPolicy Bypass -File deploy\windows\baslangic-kisayolu.ps1 [-Bekle 20] [-Kaldir]
# -Bekle: masaüstü geldikten sonra beklenen saniye. Servis geç açılırsa arayüz önbellekten açılıp
#         "Program açılıyor" gösterir (frontend/public/sw.js). Tam ekrandan çıkmak: F11, kapatmak: Alt+F4.
param([int]$Bekle = 5, [switch]$Kaldir, [switch]$NoPause)
$ErrorActionPreference = "Stop"
$Startup = [Environment]::GetFolderPath("Startup")
$Hedef = Join-Path $Startup "Plaka Bariyer.lnk"

try {
    Remove-Item (Join-Path $Startup "Plaka Arayuz.lnk") -ErrorAction SilentlyContinue   # eski elle eklenen kısayol
    if ($Kaldir) {
        Remove-Item $Hedef -ErrorAction SilentlyContinue
        Write-Host "Başlangıç kısayolu kaldırıldı." -ForegroundColor Green
        return
    }
    $sh = New-Object -ComObject WScript.Shell
    # Chrome uygulamayı kurunca masaüstüne ve Başlat menüsüne "Plaka Bariyer.lnk" koyar (chrome_proxy.exe --app-id=...)
    $kaynak = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("CommonDesktopDirectory"),
                [Environment]::GetFolderPath("Programs")) |
        ForEach-Object { Get-ChildItem $_ -Recurse -Filter "Plaka Bariyer.lnk" -ErrorAction SilentlyContinue } |
        ForEach-Object { $sh.CreateShortcut($_.FullName) } |
        Where-Object { $_.Arguments -match "--app-id=" } | Select-Object -First 1
    if (-not $kaynak) {
        throw "Kurulu 'Plaka Bariyer' uygulaması bulunamadı. Önce Chrome'da http://localhost:8585 açıp adres çubuğundaki 'Yükle' simgesine tıklayın."
    }
    $s = $sh.CreateShortcut($Hedef)
    $s.TargetPath = "cmd.exe"
    $s.Arguments = "/c timeout /t $Bekle /nobreak >nul & start `"`" `"$($kaynak.TargetPath)`" $($kaynak.Arguments) --start-fullscreen"
    $s.IconLocation = $kaynak.IconLocation
    $s.WindowStyle = 7   # cmd penceresi simge durumunda
    $s.Save()
    Write-Host "Hazır: bilgisayar açıldıktan $Bekle sn sonra Plaka Bariyer tam ekran açılacak." -ForegroundColor Green
    Write-Host "Kısayol: $Hedef"
}
catch {
    Write-Host "HATA: $_" -ForegroundColor Red
}
finally {
    if (-not $NoPause) { Read-Host "Kapatmak için Enter" | Out-Null }
}
