@echo off
REM For developers: API on :8000 with auto-reload, React dev server on :5173 (proxying /api).
start "API" cmd /k "cd /d %~dp0backend && .venv\Scripts\python -m uvicorn app.main:app --reload --port 8000"
start "WEB" cmd /k "cd /d %~dp0frontend && npm run dev"
