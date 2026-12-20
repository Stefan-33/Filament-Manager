@echo off
rem Beendet ein Spulwerk, das unsichtbar im Hintergrund laeuft.
powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^pythonw?\.exe$' -and $_.CommandLine -like '*server.py*' }; if ($p) { $p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }; 'Spulwerk wurde beendet.' } else { 'Spulwerk lief nicht.' }"
pause
