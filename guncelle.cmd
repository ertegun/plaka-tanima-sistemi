@echo off
rem Plaka Bariyer - guncelleme. plaka-guncelleme-*.zip dosyasini bu klasore kopyalayip (acmadan) cift tiklayin.
rem Onceki surume donmek icin:  guncelle.cmd -GeriAl
setlocal
cd /d "%~dp0"

net session >nul 2>&1
if %errorlevel% neq 0 (
  echo Yonetici izni isteniyor...
  if "%~1"=="" (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  ) else (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%*' -Verb RunAs"
  )
  exit /b
)

powershell -NoProfile -ExecutionPolicy Bypass -File "deploy\windows\guncelle.ps1" %*
pause
