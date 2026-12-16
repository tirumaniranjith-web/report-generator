#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=================================================="
echo "  VAPT Report Generator (Linux / Kali Setup)"
echo "=================================================="
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 is required. Install via:"
  echo "        sudo apt update && sudo apt install -y python3 python3-venv python3-pip"
  exit 1
fi

if ! python3 -c "import ensurepip" >/dev/null 2>&1; then
  echo "[ERROR] python3-venv is required on Kali / Debian / Ubuntu. Install via:"
  echo "        sudo apt update && sudo apt install -y python3-venv python3-pip"
  exit 1
fi

if [ ! -f ".venv/bin/activate" ]; then
  rm -rf .venv
  echo "[1/4] Creating Python virtual environment (.venv)..."
  python3 -m venv .venv
else
  echo "[1/4] Using existing virtual environment (.venv)."
fi

# shellcheck disable=SC1091
source .venv/bin/activate

STAMP_FILE=".venv/.deps_installed"
NEED_INSTALL=0
if ! python3 -c "import uvicorn, fastapi, docx, openpyxl, sqlalchemy" >/dev/null 2>&1; then
  NEED_INSTALL=1
fi
if [ ! -f "$STAMP_FILE" ]; then
  NEED_INSTALL=1
fi

if [ "$NEED_INSTALL" -eq 1 ]; then
  echo "[2/4] Installing Python dependencies (first run may take 1-2 minutes)..."
  pip install --quiet --upgrade pip || true
  pip install --quiet -r backend/requirements.txt
  touch "$STAMP_FILE"
else
  echo "[2/4] Python dependencies already verified."
fi

if ! command -v libreoffice >/dev/null 2>&1 && ! command -v soffice >/dev/null 2>&1; then
  echo "[INFO] LibreOffice not found. DOCX and XLSX work natively; install for PDF export:"
  echo "       sudo apt update && sudo apt install -y libreoffice"
fi

echo "[3/4] Starting Web Dashboard at http://127.0.0.1:8000 ..."
if [ -n "${DISPLAY:-}" ]; then
  echo "[4/4] Browser will open automatically once ready. Press Ctrl+C to stop."
  exec python3 vapt_cli.py serve --host 127.0.0.1 --port 8000 --open
else
  echo "[4/4] Open http://127.0.0.1:8000 in your browser. Press Ctrl+C to stop."
  exec python3 vapt_cli.py serve --host 127.0.0.1 --port 8000
fi
