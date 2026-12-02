@echo off
rem Plaka Bariyer - Windows servisini kurar/yeniden kurar. Cift tiklayin, Windows onay sorarsa Evet deyin.
setlocal
cd /d "%~dp0"

net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Yonetici izni isteniyor...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\windows\install-service.ps1"
echo.
sc query PlakaBariyer | find "STATE"
echo Tarayici: http://localhost:8585
pause
