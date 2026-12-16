@echo off
echo Starting VAPT Report Generator - CERT-In Edition...
cd /d "%~dp0backend"
start "" http://127.0.0.1:8000
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
