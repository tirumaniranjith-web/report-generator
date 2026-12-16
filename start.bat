@echo off
title VAPT Report Generator - CERT-In Edition
echo Starting VAPT Report Generator - CERT-In Edition...
cd /d "%~dp0backend"
start "" /b cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8000"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 (
    echo.
    echo Server exited with an error. Press any key to close...
    pause >nul
)

