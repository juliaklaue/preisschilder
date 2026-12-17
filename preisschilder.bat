@echo off
rem Preisschilder aus Terra-Rechnung(en) erzeugen.
rem Rechnungs-PDF(s) einfach mit der Maus auf diese Datei ziehen.
rem Python wird automatisch gefunden oder beim ersten Start ueber uv heruntergeladen.
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"

rem Automatisches Update von GitHub (ohne Internet geht es einfach mit der alten Version weiter).
rem Die BAT selbst wird erst ganz am Ende ersetzt (preisschilder.bat.neu).
if exist VERSION if not defined PREISSCHILDER_KEIN_UPDATE powershell -NoProfile -ExecutionPolicy Bypass -Command "try { [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $r='https://raw.githubusercontent.com/juliaklaue/preisschilder/main'; $neu=(Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 \"$r/VERSION\").Content.Trim(); $alt=(Get-Content VERSION -Raw).Trim(); if ($neu -and $neu -ne $alt) { Write-Host \"Update von Version $alt auf $neu ...\"; $z=Join-Path $env:TEMP 'preisschilder-update.zip'; $t=Join-Path $env:TEMP 'preisschilder-update'; Invoke-WebRequest -UseBasicParsing -TimeoutSec 120 'https://github.com/juliaklaue/preisschilder/archive/refs/heads/main.zip' -OutFile $z; if (Test-Path $t) { Remove-Item -Recurse -Force $t }; Expand-Archive -Force $z $t; $q=Join-Path $t 'preisschilder-main'; foreach ($f in 'preisschilder.py','requirements.txt','README.md','VERSION') { Copy-Item -Force (Join-Path $q $f) $f }; Copy-Item -Force (Join-Path $q 'preisschilder.bat') 'preisschilder.bat.neu'; Remove-Item -Recurse -Force $t,$z } } catch { }"

rem Feste uv-Version + Pruefsumme (https://github.com/astral-sh/uv/releases)
set "UV_VERSION=0.13.12"
set "UV_SHA256=12c4aa5774d2924cbc8b9b7a6b351951f9dfc5d7f11995742ed558434114bd1d"

if "%~1"=="" (
  echo Bitte die Rechnungs-PDF mit der Maus auf diese Datei ziehen.
  echo.
  pause
  exit /b 1
)

set "UV=windows\uv.exe"
if not exist "%UV%" (
  where uv >nul 2>nul && set "UV=uv"
)
if "%UV%"=="windows\uv.exe" if not exist "windows\uv.exe" (
  echo Erster Start: lade uv %UV_VERSION% herunter ...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $z=Join-Path $env:TEMP 'uv-preisschilder.zip'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/%UV_VERSION%/uv-x86_64-pc-windows-msvc.zip' -OutFile $z; if ((Get-FileHash -Algorithm SHA256 $z).Hash -ne '%UV_SHA256%') { Remove-Item $z; throw 'Pruefsumme stimmt nicht - Download abgebrochen.' }; Expand-Archive -Force $z 'windows'; Remove-Item $z"
  if not exist "windows\uv.exe" (
    echo.
    echo FEHLER: uv konnte nicht heruntergeladen werden. Besteht eine Internetverbindung?
    pause
    exit /b 1
  )
)

echo Erzeuge Preisschilder ... (beim ersten Start wird ggf. Python eingerichtet, das dauert etwas)
echo.
"%UV%" run --quiet --isolated --no-project --python ">=3.9" --with-requirements requirements.txt preisschilder.py %*
if errorlevel 1 (
  echo.
  echo FEHLER beim Erzeugen der Preisschilder. Fuer den ersten Start wird Internet benoetigt.
)
echo.
pause
if exist preisschilder.bat.neu (
  move /y preisschilder.bat.neu preisschilder.bat >nul
  exit /b
)
