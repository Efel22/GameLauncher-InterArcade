@echo off
echo Stopping the launcher server, its watchdog, and the kiosk window...

rem Kill the watchdog (the cmd.exe running start_launcher.bat's loop) by
rem matching its command line, so this doesn't close unrelated cmd windows.
powershell -NoProfile -Command ^
    "Get-CimInstance Win32_Process -Filter \"Name='cmd.exe'\" | Where-Object { $_.CommandLine -like '*start_launcher.bat*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"

rem Kill __launcher.py itself. Matched on any process whose
rem name starts with "python" (covers python.exe, pythonw.exe, and
rem versioned builds like the Microsoft Store's "pythonw3.13.exe")
rem AND whose command line contains __launcher.py - so this
rem won't touch an unrelated Python process, or an editor/IDE that
rem merely has this file open.
powershell -NoProfile -Command ^
    "Get-CimInstance Win32_Process -Filter \"Name LIKE 'python%%'\" | Where-Object { $_.CommandLine -like '*__launcher.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"

rem Kill ONLY the kiosk browser windows (matched by --kiosk in their command
rem lines) - not your regular browser windows/tabs on this PC.
powershell -NoProfile -Command ^
    "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -like '*--kiosk*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
 powershell -NoProfile -Command ^
    "Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*--kiosk*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"

echo Done - watchdog, server, and kiosk window are stopped. Your regular
echo browser windows/tabs were left alone.
pause