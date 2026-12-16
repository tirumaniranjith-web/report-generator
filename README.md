# VAPT Report Generator – CERT-In Edition

Automated, template-preserving **CERT-In VAPT Reporting Platform** for **Web Application**, **Mobile Application**, and **API** Security Assessments (**Black Box** & **Grey Box**), usable via **Web Dashboard** and **CLI (Windows, Linux, and Kali Linux)**.

---

## Visual Walkthrough

### 1. AppSec Reporting Dashboard (Direct Local Access)
Track total generated reports, severity counts (`Critical` to `Informational`), assessment breakdown (`Web`, `Mobile`, `API`, `Black Box`, `Grey Box`), recent reports, and audit logs.

![Dashboard Overview](docs/screenshots/01_dashboard.png)

### 2. Automatic Template Selection (6 CERT-In Templates)
Select your **Assessment Category** and **Testing Methodology**—the matching CERT-In `.docx` template loads automatically with structural preview.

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
Inspect, replace, or roll back any of the six independent CERT-In templates without affecting the others.

![Template Management](docs/screenshots/07_template_management.png)

> See the full step-by-step guide in [docs/USER_MANUAL.md](docs/USER_MANUAL.md).

---

## Quick Start

### Windows
Double-click **`start.bat`** or run:
```powershell
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000`** (direct local access, no login required).

### Kali Linux / Ubuntu / Linux
```bash
chmod +x start-linux-kali.sh
./start-linux-kali.sh
```
*(Optional for PDF export on Kali Linux: `sudo apt install -y libreoffice`)*

---

## Command-Line Interface (CLI) — Kali Linux / Linux / Windows

Run report generation directly from your terminal without opening a browser:

```bash
# 1. List all 6 CERT-In templates
python3 vapt_cli.py templates list

# 2. Analyze a POC Word document
python3 vapt_cli.py analyze --category web --poc sample_poc.docx

# 3. Generate CERT-In DOCX (+ optional PDF and XLSX)
python3 vapt_cli.py generate \
  --category web \
  --methodology blackbox \
  --customer "Customer Name" \
  --app "Application Portal" \
  --url "https://portal.example.com" \
  --poc sample_poc.docx \
  --output ./output \
  --xlsx --pdf

# 4. Launch the Web UI server from CLI
python3 vapt_cli.py serve --host 127.0.0.1 --port 8000
```
