@echo off
REM One-time setup: installs Python + web dependencies and builds the app.
REM Needs Python 3.10+ and Node.js 20+ installed on this computer.
cd /d "%~dp0backend"
if not exist .venv python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
cd /d "%~dp0frontend"
call npm install
call npm run build
echo.
echo Setup finished. Double-click start.bat to run the system.
pause
