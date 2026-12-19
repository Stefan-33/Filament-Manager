@echo off
rem Anycubic-Druckhistorie testen: installiert die Bibliothek und startet das Testskript.
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python wurde nicht gefunden. Bitte zuerst Python von python.org installieren.
  pause
  exit /b 1
)
echo Installiere/aktualisiere die Bibliothek (einmalig, dauert kurz) ...
py -m pip install --user --quiet --upgrade --no-warn-script-location anycubic-cloud-api aiohttp
echo.
py anycubic_test.py
echo.
pause
