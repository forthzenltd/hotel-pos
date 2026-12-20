@echo off
REM Starts Apple Hotel POS. Keep this window open while staff are using the system.
cd /d "%~dp0backend"
if not exist .venv (
  echo Please run setup.bat first.
  pause
  exit /b 1
)
if not exist "..\frontend\dist\index.html" (
  echo The web app is not built yet. Please run setup.bat first.
  pause
  exit /b 1
)
echo.
echo  Apple Hotel POS is starting...
echo  On this computer open:  http://localhost:8000
echo  On staff phones/tablets (same Wi-Fi) open one of:
powershell -NoProfile -Command "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | ForEach-Object { '      http://' + $_.IPAddress + ':8000' }"
echo.
start "" http://localhost:8000
.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
