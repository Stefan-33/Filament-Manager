@echo off
rem Nimmt Spulwerk wieder aus dem Windows-Autostart.
set "ZIEL=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Spulwerk.vbs"
if exist "%ZIEL%" (
  del "%ZIEL%"
  echo Spulwerk ist aus dem Autostart entfernt.
) else (
  echo Spulwerk war nicht im Autostart.
)
echo Ein laufendes Spulwerk beendest du mit spulwerk_beenden.bat.
pause
