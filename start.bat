@echo off
rem Spulwerk starten: installiert beim ersten Mal die Bausteine, startet den Server und oeffnet den Browser.
cd /d "%~dp0app"
title Spulwerk
rem Laeuft Spulwerk schon (z.B. per Autostart im Hintergrund)? Dann nur den Browser oeffnen.
powershell -NoProfile -Command "try{Invoke-WebRequest -UseBasicParsing http://localhost:8765/api/rev -TimeoutSec 2 | Out-Null; exit 0}catch{exit 1}" >nul 2>nul
if not errorlevel 1 (
  echo Spulwerk laeuft schon im Hintergrund. Der Browser wird geoeffnet.
  start "" http://localhost:8765
  timeout /t 3 >nul
  exit /b 0
)
where py >nul 2>nul
if errorlevel 1 (
  echo Python wurde nicht gefunden. Bitte zuerst Python von python.org installieren.
  pause
  exit /b 1
)
py -m pip install --user --quiet --disable-pip-version-check --no-warn-script-location -r requirements.txt
start "" http://localhost:8765
py server.py
pause
