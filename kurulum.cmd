@echo off
rem Plaka Bariyer - tek tikla Windows kurulumu
rem 1) On kosullar (Python, Node.js, VC++ Runtime)  2) Uygulama  3) Istege bagli Windows servisi
setlocal
cd /d "%~dp0"

net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Yonetici izni isteniyor...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

echo ================================================
echo  1/3  On kosullar: Python, Node.js, VC++ Runtime
echo ================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\windows\on-kosullar.ps1" || goto :hata

echo.
echo ================================================
echo  2/3  Uygulama kurulumu
echo ================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\windows\install.ps1" || goto :hata

echo.
echo ================================================
echo  3/3  Windows servisi
echo ================================================
choice /c EH /m "Windows servisi olarak kurulsun mu (bilgisayar acilinca otomatik baslar)? E=Evet H=Hayir"
if errorlevel 2 goto :bitti
rem NSSM: once installers\nssm.exe (internetsiz paket), yoksa PATH, o da yoksa winget
if not exist "installers\nssm.exe" (
  where nssm >nul 2>&1 || winget install -e --id NSSM.NSSM --accept-source-agreements --accept-package-agreements
)
powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\windows\install-service.ps1" || goto :hata

:bitti
echo.
echo Kurulum tamamlandi. Tarayici: http://localhost:8585
echo Ilk admin parolasi: data\ILK_ADMIN_PAROLASI.txt (uygulama ilk calistiginda olusur)
pause
exit /b 0

:hata
echo.
echo HATA: Kurulum yarida kaldi. Yukaridaki mesaji kontrol edin. Ayrinti: docs\KURULUM.md
pause
exit /b 1
