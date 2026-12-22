@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" (
    call ".venv\Scripts\activate.bat"
)
if not exist "frontend\dist\index.html" (
    echo Building React frontend...
    cd frontend
    call npm.cmd install
    call npm.cmd run build
    cd ..
)
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
uvicorn app.main:app --host 127.0.0.1 --port 8000
