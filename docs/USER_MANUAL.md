# VAPT Report Generator: User Help Manual

Welcome to **VAPT Report Generator**. This guide walks you through every step of converting simple Vulnerability POC Word documents (`.docx`) into complete, customer-ready **VAPT Reports** while preserving your exact Word template formatting.

---

## 1. Setup, Starting & Accessing the Application

### Windows (One-Click Launcher)
1. Install **Python 3.10+** from [python.org/downloads](https://www.python.org/downloads/) and check **"Add python.exe to PATH"**.
2. Open the project folder (`report-generator/` or extracted `report-generator-main/`) and double-click **`start.bat`**.
3. On first run, `start.bat` automatically creates `.venv`, installs dependencies from `backend\requirements.txt`, waits for the health check, and opens **`http://127.0.0.1:8000`** with **Direct Local Access** (no login required).

![Windows Setup and Launch](screenshots/setup_windows.png)

### Kali Linux / Ubuntu / Linux
1. Clone the repo and run the setup script:
   ```bash
   git clone https://github.com/tirumaniranjith-web/report-generator.git
   cd report-generator
   chmod +x start-linux-kali.sh
   ./start-linux-kali.sh
   ```
2. If `python3-venv` is missing on Kali/Debian, install it with `sudo apt update && sudo apt install -y python3 python3-venv python3-pip`.
3. *(Optional)* Install LibreOffice (`sudo apt install -y libreoffice`) for PDF export.

![Kali Linux Setup and Launch](screenshots/setup_kali.png)

### Command-Line Interface (CLI)
After running first-time setup once, `vapt_cli.py` automatically uses `.venv`:
```bash
python vapt_cli.py templates list        # use python3 on Linux/Kali
python vapt_cli.py analyze --category web --poc sample_poc.docx
python vapt_cli.py generate --category web --methodology blackbox --customer "Acme Financial" --app "Customer Portal" --poc sample_poc.docx --output ./output --xlsx --pdf
python vapt_cli.py serve --host 127.0.0.1 --port 8000 --open
```

![CLI Setup and Usage](screenshots/setup_cli.png)

---

## 2. Dashboard Overview

The **Dashboard** displays live reporting metrics across all generated assessments:
- **Total Reports Generated** and **Total Vulnerabilities Reported**
- **Severity Breakdown**: Critical, High, Medium, Low, and Informational counts
- **Assessment Coverage**: Web, Mobile, API, Black Box, Grey Box, iOS, and Android report counts
- **Recent Generated Reports** & **Security Audit Log**

![Dashboard Overview](screenshots/01_dashboard.png)

Click **Create New Report** (top right or left sidebar) to start a new assessment report.

---

## 3. Preparing Your Input POC Word Document (`.docx`)

Your POC Word document only needs to contain:
- **Vulnerability Name**
- **Severity** (`Critical`, `High`, `Medium`, `Low`, or `Informational`)
- **POC Screenshots** (single or multiple screenshots per vulnerability)

### Supported POC Formats

**Option A — Labeled format:**
```text
Vulnerability Name: SQL Injection
Severity: Critical
[Screenshot 1]
[Screenshot 2]

Vulnerability Name: Missing Security Headers
Severity: Low
[Screenshot 1]
```

**Option B — Compact title + severity format:**
```text
Cross-Origin Resource Sharing (CORS)
Severity: Medium
[Screenshot 1]
```

> **Tip:** You do **not** need to write lengthy descriptions, impacts, recommendations, or OWASP mappings in the POC document—the platform generates them automatically for your review.

---

## 4. Step-by-Step Report Generation Wizard

### Step 1: Select Assessment Category & Methodology (Automatic Template Selection)

1. Choose **Assessment Category**:
   - `Web Application Security Testing`
   - `Mobile Application Security Testing`
   - `API Security Testing`
2. Choose **Testing Methodology / Mobile Platform**:
   - Web & API: `Black Box` or `Grey Box`
   - Mobile: `iOS` or `Android`
3. The application automatically selects the matching VAPT template (`Web_BlackBox_Template.docx`, `Web_GreyBox_Template.docx`, etc.), verifies its availability, and lets you click **Preview Structure** before continuing.

![Step 1 Assessment Category and Automatic Template Selection](screenshots/02_step1_template_selection.png)

---

### Step 2: Enter Customer, Application & Optional Scope Details

Fill in the customer and engagement details:
- **Customer Name** *(required)* — e.g., `Customer Name`
- **Application Name** *(required)* — e.g., `Application Portal`
- **Application URL / API Base URL**
- **Document ID (Optional)** — Leave blank if not required; Document Control keeps it empty unless entered manually
- **Assessment Start Date**, **End Date**, **Report Date**, and **Report Version**
- **Prepared By** and **Reviewed By (Optional)**
- **Testing Environment** and **OWASP Edition**
- **Engagement Scope (Optional)** — Leave blank or enter custom scope text manually

![Step 2 Customer and Scope Details](screenshots/03_step2_customer_scope.png)

---

### Step 3: Upload POC Word Documents

1. Drag and drop one or multiple `.docx` POC files (or click **Browse DOCX Files**).
2. Review file names and sizes, remove any unintended file, and click **Analyze POC Documents**.

![Step 3 POC Word Document Upload](screenshots/04_step3_poc_upload.png)

During analysis, the engine automatically:
- Extracts vulnerability titles, severities, and lossless screenshots
- Flags missing severities, duplicate titles, or missing screenshots for review
- Sorts findings **`Critical → High → Medium → Low → Informational`** (preserving original order within each severity)
- Generates sequential **`Fig X.Y`** captions for every screenshot
- Maps each finding to the appropriate **OWASP Top 10** category (without mixing Web, Mobile, and API taxonomies)
- Generates professional VAPT-style **Description**, **Observation**, **Security Impact**, **CWE/CVE**, **Recommendation**, and **References**

---

### Step 4: Review, Edit & Approve Findings

Before generating the final Word document, review everything in the **Findings Review Dashboard**:

1. **Dynamic Severity Statistics**: Counts and percentages update immediately whenever you edit, add, delete, or reorder a finding.
2. **Inline Editing & Reordering**:
   - Change any severity via the dropdown—serial numbers, `Fig X.Y` captions, executive summary rows, and internal bookmarks recalculate automatically.
   - Click the **Screenshot Count** button to inspect POC images and `Fig X.Y` captions in a lightbox.
   - Click the **Edit (pencil)** icon to modify Title, Severity, CWE, Asset URL, OWASP Category, Description, Observation, Impact, or Recommendation.
   - Use **Up / Down** arrows to adjust order, **+ Add Finding** to add manual findings, or **Remove Duplicates** if duplicates were flagged.
3. **OWASP Application State**:
   - In the generated VAPT Word report, the OWASP table lists **category names only** (without `A01:2025 –` prefixes) and marks each category **`Safe`** or **`Unsafe`** strictly based on the findings present.
4. Check the **Approval Confirmation** box and click **Generate VAPT Report**.

![Step 4 Findings Review and Editing Dashboard](screenshots/05_step4_findings_review.png)

---

### Step 5: Quality Assurance Score & Downloads

The **Report Quality Assurance Engine** checks every generated `.docx` file before download:
- Customer & Application populated (zero unresolved template placeholders)
- Document ID & Engagement Scope match manual inputs
- All findings sorted by severity and placed on **separate pages** (no two vulnerabilities share a page)
- Native 3D Pie Chart & Overall Conclusion updated (Conclusion displays **only found severity counts** in their respective severity colors)
- Every Summary `S. No` (`1, 2, 3...`) contains a working offline Word hyperlink jumping directly to that finding's Detailed Observation
- Zero broken images and synchronized `Fig X.Y` captions

Download any format directly:
- **Final DOCX** (`CustomerName_ApplicationName_AssessmentType_Methodology_VAPT_Report_Date.docx`)
- **Final PDF** (rendered via Microsoft Word / LibreOffice)
- **Vulnerability Summary XLSX**
- **OWASP Summary XLSX**

![Step 5 QA Verification and Downloads](screenshots/06_step5_qa_downloads.png)

---

## 5. Template Management (6 Independent Templates)

Navigate to **Template Management** in the left sidebar to manage all six VAPT templates independently:
1. `Web_BlackBox_Template.docx`
2. `Web_GreyBox_Template.docx`
3. `Mobile_iOS_Template.docx`
4. `Mobile_Android_Template.docx`
5. `API_BlackBox_Template.docx`
6. `API_GreyBox_Template.docx`

- Click **Preview** to inspect preserved sections, table counts, and version history.
- Click **Replace** to upload an updated `.docx` template for that specific slot (with optional automatic stripping of customer/vendor header logos). Replacing one template never modifies the other five.
- Click **Restore** inside Preview to roll back to any previous template version.

![Template Management](screenshots/07_template_management.png)

---

## 6. Additional Modules

- **Generated Reports**: Browse past assessments, preview findings, or re-download DOCX, PDF, and XLSX files.
- **Vulnerability Library**: Add or customize reusable vulnerability descriptions, impacts, recommendations, and CWE mappings.
- **OWASP Assessment**: Inspect Web (`OWASP Top 10:2025 / 2021 + WSTG`), Mobile (`Mobile Top 10:2024 + MASVS/MASTG`), and API (`API Security Top 10:2023`) category rules.
- **Report Comparison**: Compare a baseline report against a newer report to track Newly Discovered, Remaining, Severity Changes, OWASP Changes, and Absent findings (absent findings are flagged for reassessment confirmation rather than auto-closed).
- **Settings**: Configure default OWASP editions, optional AI settings, temp upload cleanup, and view security audit logs.

---

## 7. Troubleshooting

| Issue | Resolution |
|---|---|
| `127.0.0.1` refused to connect (`ERR_CONNECTION_REFUSED`) | Ensure you ran `start.bat` (Windows) or `./start-linux-kali.sh` (Kali/Linux) so `.venv` and `backend/requirements.txt` are installed, then wait for `Uvicorn running on http://127.0.0.1:8000`. |
| Python not found on Windows | Install Python 3.10+ from `python.org/downloads` and check **"Add python.exe to PATH"**. |
| `python3-venv` missing on Kali/Ubuntu | Run `sudo apt update && sudo apt install -y python3-venv python3-pip` and re-run `./start-linux-kali.sh`. |
| Upload rejected (`Invalid DOCX` / `Missing Severity`) | Ensure the POC file is a valid `.docx` (not `.doc` or `.pdf`). Assign severities in Step 4 before generating. |
| PDF export unavailable | Ensure Microsoft Word (Windows) or LibreOffice (`soffice`) is installed. DOCX and XLSX downloads always work independently. |
