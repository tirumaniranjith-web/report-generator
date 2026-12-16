# VAPT Report Generator

Automated, template-preserving **VAPT Reporting Platform** for **Web Application**, **Mobile Application (`iOS` & `Android`)**, and **API** Security Assessments (**Black Box** & **Grey Box**), usable via **Web Dashboard** and **CLI (Windows, Linux, and Kali Linux)**.

> **New users:** Jump straight to the [Setup Guide (Windows, Kali Linux & CLI)](#setup-guide-windows-kali-linux--cli) below.

---

## Setup Guide (Windows, Kali Linux & CLI)

### Prerequisites
- **Python 3.10 or newer** (required on all platforms)
  - **Windows:** Download from [python.org/downloads](https://www.python.org/downloads/) and **check `"Add python.exe to PATH"`** during installation.
  - **Kali / Ubuntu / Debian:** Install `python3`, `python3-venv`, and `python3-pip` if not already installed.
- **Optional (for PDF export only):** Microsoft Word (Windows) or LibreOffice (`sudo apt install -y libreoffice` on Linux/Kali). **DOCX and XLSX exports work out of the box** without Office or LibreOffice.
- **No Node.js required:** The production frontend (`frontend/dist/`) is pre-built and served directly by the backend.

---

### 1. Windows Setup (One-Click Web Dashboard)

1. Download or clone the repository:
   ```powershell
   git clone https://github.com/tirumaniranjith-web/report-generator.git
   cd report-generator
   ```
   *(If you downloaded the ZIP from GitHub, extract it and open the inner `report-generator-main` folder.)*
2. Double-click **`start.bat`** (or run `.\start.bat` in PowerShell / Command Prompt).
3. On the first run, `start.bat` automatically:
   - Checks that Python 3.10+ is available
   - Creates an isolated `.venv` virtual environment
   - Installs all Python dependencies from `backend\requirements.txt`
   - Starts the local server and **waits until `http://127.0.0.1:8000/api/health` is ready** before opening your browser (preventing `ERR_CONNECTION_REFUSED`).
4. Keep the launcher terminal window open while using the dashboard at **`http://127.0.0.1:8000`** (direct local access, no login required).

![Windows Setup and Launch](docs/screenshots/setup_windows.png)

<details>
<summary>Manual Windows PowerShell setup (if you prefer running commands yourself)</summary>

```powershell
cd path\to\report-generator
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
python vapt_cli.py serve --host 127.0.0.1 --port 8000 --open
```

</details>

---

### 2. Kali Linux / Ubuntu / Linux Setup

1. Clone the repository and run the setup launcher:
   ```bash
   git clone https://github.com/tirumaniranjith-web/report-generator.git
   cd report-generator
   chmod +x start-linux-kali.sh
   ./start-linux-kali.sh
   ```
2. If Kali/Debian reports `python3-venv` is missing, install it once:
   ```bash
   sudo apt update && sudo apt install -y python3 python3-venv python3-pip
   ```
3. *(Optional)* Install LibreOffice to enable PDF export alongside DOCX and XLSX:
   ```bash
   sudo apt update && sudo apt install -y libreoffice
   ```
4. Once `Uvicorn running on http://127.0.0.1:8000` appears, open **`http://127.0.0.1:8000`** in your browser (if a desktop `$DISPLAY` is active, it opens automatically).

![Kali Linux Setup and Launch](docs/screenshots/setup_kali.png)

---

### 3. Command-Line Interface (CLI) — Windows, Linux & Kali

You can analyze POC documents, generate VAPT reports, manage the 6 templates, or launch the web server directly from your terminal using `vapt_cli.py`.

> **First-time CLI setup:** Run `start.bat` (Windows) or `./start-linux-kali.sh` (Linux/Kali) once—or create `.venv` manually and install `backend/requirements.txt`. Once `.venv` exists, `vapt_cli.py` automatically uses `.venv` even if you haven't activated it!

```bash
# 1. List all 6 VAPT templates
python vapt_cli.py templates list        # use python3 on Linux/Kali

# 2. Analyze a POC Word document
python vapt_cli.py analyze --category web --poc sample_poc.docx

# 3. Generate VAPT DOCX (+ optional PDF and XLSX)
python vapt_cli.py generate \
  --category web \
  --methodology blackbox \
  --customer "Acme Financial" \
  --app "Customer Portal" \
  --url "https://portal.example.com" \
  --poc sample_poc.docx \
  --output ./output \
  --xlsx --pdf

# 4. Launch the Web UI server from CLI (auto-opens browser when ready)
python vapt_cli.py serve --host 127.0.0.1 --port 8000 --open
```

![CLI Setup and Usage](docs/screenshots/setup_cli.png)

---

### 4. Troubleshooting Common Setup Issues

| Symptom | Cause | Fix |
|---|---|---|
| `127.0.0.1 refused to connect` (`ERR_CONNECTION_REFUSED`) | Dependencies weren't installed yet or browser opened before server finished starting | Use the updated `start.bat` (or run `pip install -r backend/requirements.txt` inside `.venv`), wait for `Uvicorn running on http://127.0.0.1:8000`, then refresh. |
| `Python 3.10 or newer was not found` (Windows) | Python is missing or not added to `PATH` | Re-run the Python installer from [python.org](https://www.python.org/downloads/) and check **"Add python.exe to PATH"**. |
| `Missing Python dependency` when running `vapt_cli.py` | `.venv` has not been created yet | Run `start.bat` (Windows) or `./start-linux-kali.sh` (Linux/Kali) once to create `.venv` and install dependencies. |
| `python3-venv is required` / `ensurepip` error (Kali/Ubuntu) | Debian/Kali separates `venv` from base `python3` | Run `sudo apt update && sudo apt install -y python3-venv python3-pip` and re-run `./start-linux-kali.sh`. |
| `bad interpreter` or `\r` errors running `.sh` on Linux | File copied with Windows CRLF line endings | Run `sed -i 's/\r$//' start-linux-kali.sh` and `chmod +x start-linux-kali.sh`. |
| PDF render skipped | LibreOffice / MS Word not installed | Install LibreOffice (`sudo apt install -y libreoffice` on Kali) or MS Word on Windows. DOCX and XLSX always generate natively. |

---

## Visual Walkthrough

### 1. AppSec Reporting Dashboard (Direct Local Access)
Track total generated reports, severity counts (`Critical` to `Informational`), assessment breakdown (`Web`, `Mobile`, `API`, `Black Box`, `Grey Box`, `iOS`, `Android`), recent reports, and audit logs.

![Dashboard Overview](docs/screenshots/01_dashboard.png)

### 2. Automatic Template Selection (6 VAPT Templates)
Select your **Assessment Category** and **Testing Methodology**—the matching VAPT `.docx` template loads automatically with structural preview.

![Step 1 Automatic Template Selection](docs/screenshots/02_step1_template_selection.png)

### 3. Customer, Application & Optional Document ID / Scope
Enter Customer Name, Application Name, URL, and Assessment Dates. **Document ID** and **Engagement Scope** are optional and stay blank unless entered manually.

![Step 2 Customer and Scope](docs/screenshots/03_step2_customer_scope.png)

### 4. Simple POC Word Document Upload
Upload one or multiple `.docx` POC files containing only **Vulnerability Name**, **Severity**, and **Screenshots**.

![Step 3 POC Upload](docs/screenshots/04_step3_poc_upload.png)

### 5. Automated Extraction, OWASP-Prefixed Titles & Review Dashboard
Every finding is automatically sorted severity-wise, prefixed with its OWASP category (for example, `Security Misconfiguration - Missing Security Headers`), assigned `Fig X.Y` captions, and enriched with simple human-style descriptions, impacts, and recommendations.

![Step 4 Findings Review](docs/screenshots/05_step4_findings_review.png)

### 6. QA Verification & Multi-Format Exports
Automated QA checks verify bookmarks, clickable Executive Summary serial numbers, page-by-page vulnerability isolation, color-coded Conclusion counts, and export to **DOCX**, **PDF**, **Vulnerability Summary XLSX**, and **OWASP Summary XLSX**.

![Step 5 QA and Downloads](docs/screenshots/06_step5_qa_downloads.png)

### 7. Template Management
Inspect, replace, or roll back any of the six independent VAPT templates without affecting the others.

![Template Management](docs/screenshots/07_template_management.png)

> See the full step-by-step usage guide in [docs/USER_MANUAL.md](docs/USER_MANUAL.md).
