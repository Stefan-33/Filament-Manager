@echo off
rem Test 2: Filamente im Slicer, ACE-Slots und Slot-Zuordnung anzeigen (nur lesen).
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python wurde nicht gefunden. Bitte zuerst Python von python.org installieren.
  pause
  exit /b 1
)
py -m pip install --user --quiet --upgrade --no-warn-script-location anycubic-cloud-api aiohttp
echo.
py anycubic_details.py
echo.
pause
