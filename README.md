# VAPT Report Generator – CERT-In Edition

Automated, template-preserving CERT-In VAPT reporting platform for **Web Application**, **Mobile Application**, and **API** security assessments (**Black Box** & **Grey Box**).

## Features
- **Six-Template Management & Automatic Selection**: Manages `Web_BlackBox_Template.docx`, `Web_GreyBox_Template.docx`, `Mobile_BlackBox_Template.docx`, `Mobile_GreyBox_Template.docx`, `API_BlackBox_Template.docx`, and `API_GreyBox_Template.docx` with version history and rollback.
- **Intelligent POC DOCX Extraction**: Extracts vulnerability names, severities, and lossless POC screenshots from single or multiple simple Word POC documents; flags missing severity, duplicates, and missing evidence.
- **Severity-Wise Sorting & Statistics**: Automatically orders findings `Critical → High → Medium → Low → Informational` while preserving original order within each severity.
- **Automatic Figure Captions (`Fig X.Y`)**: Synchronized with Finding IDs (`VAPT-001`) and recalculated dynamically on reorder/edit.
- **Category-Isolated OWASP Mapping**: Supports Web (`OWASP Top 10:2025 / 2021 + WSTG`), Mobile (`OWASP Mobile Top 10:2024 + MASVS/MASTG`), and API (`OWASP API Security Top 10:2023`) with evidence-based `Unsafe / Safe / Not Tested / Inconclusive / Not Applicable` statuses.
- **OOXML Template Preservation Engine**: Updates cover metadata, Document Control, Engagement Scope, OWASP table, native 3D Pie Chart (`chart1.xml` + embedded Excel), Executive Summary, Detailed Observation 11-row tables, and Overall Conclusion directly in the master DOCX XML.
- **Offline Word Bookmarks & Clickable Hyperlinks**: Every Executive Summary `S. No` links directly to its Detailed Observation (`vapt_obs_X`), with `Back to Summary` navigation.
- **QA Verification & Exports**: Automated 13-point OOXML QA check + DOCX, PDF (MS Word COM / LibreOffice), Vulnerability Summary XLSX, and OWASP Summary XLSX exports.
- **Security Controls**: JWT authentication, RBAC (`admin`, `analyst`, `reviewer`), XXE/ZIP-bomb upload validation, temporary upload auto-cleanup, and audit logging.

## Quick Start
```powershell
cd certin-vapt-platform/backend
pip install -r requirements.txt
cd ../frontend
npm install
npm run build
cd ../backend
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000`. Default accounts:
- `admin` / `Admin@CERTIN2026`
- `analyst` / `Analyst@CERTIN2026`
- `reviewer` / `Reviewer@CERTIN2026`
