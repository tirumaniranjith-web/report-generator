#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== VAPT Report Generator - CERT-In Edition (Linux / Kali) ==="

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required. Install via: sudo apt update && sudo apt install -y python3 python3-venv python3-pip"
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "[1/3] Creating Python virtual environment (.venv)..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "[2/3] Installing/verifying Python dependencies..."
pip install --quiet --upgrade pip
pip install --quiet -r backend/requirements.txt

if ! command -v libreoffice >/dev/null 2>&1 && ! command -v soffice >/dev/null 2>&1; then
  echo "Note: LibreOffice not found. DOCX and XLSX work natively; install 'libreoffice' for PDF export on Kali:"
  echo "      sudo apt install -y libreoffice"
fi

echo "[3/3] Starting Web Dashboard at http://127.0.0.1:8000 ..."
cd backend
exec python3 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
