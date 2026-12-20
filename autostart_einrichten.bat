@echo off
rem Richtet Spulwerk im Windows-Autostart ein: startet dann bei jeder Anmeldung unsichtbar im Hintergrund.
cd /d "%~dp0app"
title Spulwerk Autostart einrichten
where py >nul 2>nul
if errorlevel 1 (
  echo Python wurde nicht gefunden. Bitte zuerst Python von python.org installieren.
  pause
  exit /b 1
)
echo Bausteine werden geprueft ...
py -m pip install --user --quiet --disable-pip-version-check --no-warn-script-location -r requirements.txt
set "ZIEL=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Spulwerk.vbs"
> "%ZIEL%" echo CreateObject("WScript.Shell").Run "wscript ""%~dp0spulwerk_im_hintergrund.vbs""", 0, False
echo.
echo Fertig: Spulwerk startet ab jetzt bei jeder Anmeldung von selbst (ohne Fenster).
echo Eintrag: %ZIEL%
echo.
rem Laeuft schon ein Spulwerk? Sonst jetzt gleich im Hintergrund starten.
powershell -NoProfile -Command "try{Invoke-WebRequest -UseBasicParsing http://localhost:8765/api/rev -TimeoutSec 2 | Out-Null; exit 0}catch{exit 1}" >nul 2>nul
if errorlevel 1 (
  wscript "%~dp0spulwerk_im_hintergrund.vbs"
  timeout /t 4 >nul
)
start "" http://localhost:8765
echo Spulwerk ist im Browser geoeffnet. Dieses Fenster kann zu.
pause
