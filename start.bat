@echo off
setlocal EnableExtensions
title VAPT Report Generator - Windows Launcher
cd /d "%~dp0"

echo ==================================================
echo   VAPT Report Generator (Windows Setup ^& Launch)
echo ==================================================
echo.

REM 1. Locate Python 3.10+ (prefer 'python', fallback to 'py -3')
set "PY_CMD="
where python >nul 2>&1
if %errorlevel% equ 0 (
    python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if %errorlevel% equ 0 set "PY_CMD=python"
)
if not defined PY_CMD (
    where py >nul 2>&1
    if %errorlevel% equ 0 (
        py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
        if %errorlevel% equ 0 set "PY_CMD=py -3"
    )
)
if not defined PY_CMD (
    echo [ERROR] Python 3.10 or newer was not found on your system.
    echo.
    echo Please install Python from: https://www.python.org/downloads/
    echo IMPORTANT: Check "Add python.exe to PATH" during installation.
    echo.
    pause
    exit /b 1
)

REM 2. Create virtual environment if missing
if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating Python virtual environment ^(.venv^)...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Using existing virtual environment ^(.venv^).
)

set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "REQ_FILE=%~dp0backend\requirements.txt"
set "STAMP_FILE=%~dp0.venv\.deps_installed"
set "NEED_INSTALL=0"

"%VENV_PY%" -c "import uvicorn, fastapi, docx, openpyxl, sqlalchemy" >nul 2>&1
if errorlevel 1 set "NEED_INSTALL=1"
if not exist "%STAMP_FILE%" set "NEED_INSTALL=1"

if "%NEED_INSTALL%"=="1" (
    echo [2/4] Installing Python dependencies ^(first run may take 1-2 minutes^)...
    "%VENV_PY%" -m pip install --upgrade pip --disable-pip-version-check
    if errorlevel 1 (
        echo [WARNING] Could not upgrade pip; continuing with current pip...
    )
    "%VENV_PY%" -m pip install -r "%REQ_FILE%" --disable-pip-version-check
    if errorlevel 1 (
        echo.
        echo [ERROR] Failed to install dependencies from backend\requirements.txt.
        echo Please check your internet connection and try running start.bat again.
        pause
        exit /b 1
    )
    echo installed>"%STAMP_FILE%"
) else (
    echo [2/4] Python dependencies already verified.
)

echo [3/4] Starting Web Dashboard at http://127.0.0.1:8000 ...
echo [4/4] Browser will open automatically once the server is ready.
echo       Keep this window open while using the app. Press Ctrl+C to stop.
echo.

"%VENV_PY%" "%~dp0vapt_cli.py" serve --host 127.0.0.1 --port 8000 --open
if errorlevel 1 (
    echo.
    echo [ERROR] Server exited with an error. Press any key to close...
    pause >nul
)
