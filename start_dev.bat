@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" (
    start "JinggQC API (8000)" cmd /k "call .venv\Scripts\activate.bat && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
) else (
    start "JinggQC API (8000)" cmd /k "uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
)
start "JinggQC Vite UI (5173)" cmd /k "cd /d "%~dp0frontend" && npm.cmd run dev"
start "" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:5173"
