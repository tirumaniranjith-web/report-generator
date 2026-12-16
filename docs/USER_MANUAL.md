# VAPT Report Generator – CERT-In Edition: User Help Manual

Welcome to **VAPT Report Generator – CERT-In Edition**. This guide walks you through every step of converting simple Vulnerability POC Word documents (`.docx`) into complete, customer-ready **CERT-In VAPT Reports** while preserving your exact Word template formatting.

---

## 1. Starting & Accessing the Application

1. Open the project directory:
   `certin-vapt-platform/`
2. Double-click **`start.bat`** (or run `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` inside `certin-vapt-platform/backend`).
3. Your browser opens **`http://127.0.0.1:8000`** with **Direct Local Access**—no username or password is required.

---

## 2. Dashboard Overview

The **Dashboard** displays live reporting metrics across all generated assessments:
- **Total Reports Generated** and **Total Vulnerabilities Reported**
- **Severity Breakdown**: Critical, High, Medium, Low, and Informational counts
- **Assessment Coverage**: Web, Mobile, API, Black Box, and Grey Box report counts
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
2. Choose **Testing Methodology**:
   - `Black Box`
   - `Grey Box`
3. The application automatically selects the matching CERT-In template (`Web_BlackBox_Template.docx`, `Web_GreyBox_Template.docx`, etc.), verifies its availability, and lets you click **Preview Structure** before continuing.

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
- Generates CERT-In-style **Description**, **Observation**, **Security Impact**, **CWE/CVE**, **Recommendation**, and **References**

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
   - In the generated CERT-In Word report, the OWASP table lists **category names only** (without `A01:2025 –` prefixes) and marks each category **`Safe`** or **`Unsafe`** strictly based on the findings present.
4. Check the **Approval Confirmation** box and click **Generate CERT-In Report**.

![Step 4 Findings Review and Editing Dashboard](screenshots/05_step4_findings_review.png)

---

### Step 5: Quality Assurance Score & Downloads

The **Report Quality Assurance Engine** checks every generated `.docx` file before download:
- Customer & Application populated (zero unresolved template placeholders)
- Document ID & Engagement Scope match manual inputs
- All findings sorted by severity and placed on **separate pages** (no two vulnerabilities share a page)
- Native 3D Pie Chart & Overall Conclusion updated (Conclusion displays **only found severity counts** in their respective severity colors)
- Every Executive Summary `S. No` (`1, 2, 3...`) contains a working offline Word hyperlink jumping directly to that finding's Detailed Observation (with a `Back to Summary` link)
- Zero broken images and synchronized `Fig X.Y` captions

Download any format directly:
- **Final DOCX** (`CustomerName_ApplicationName_AssessmentType_Methodology_CERTIN_Report_Date.docx`)
- **Final PDF** (rendered via Microsoft Word / LibreOffice)
- **Vulnerability Summary XLSX**
- **OWASP Summary XLSX**

![Step 5 QA Verification and Downloads](screenshots/06_step5_qa_downloads.png)

---

## 5. Template Management (6 Independent Templates)

Navigate to **Template Management** in the left sidebar to manage all six CERT-In templates independently:
1. `Web_BlackBox_Template.docx`
2. `Web_GreyBox_Template.docx`
3. `Mobile_BlackBox_Template.docx`
4. `Mobile_GreyBox_Template.docx`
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
| `127.0.0.1` refused to connect right after launch | Wait 3–4 seconds for startup initialization and click **Refresh**. |
| Upload rejected (`Invalid DOCX` / `Missing Severity`) | Ensure the POC file is a valid `.docx` (not `.doc` or `.pdf`). Assign severities in Step 4 before generating. |
| PDF export unavailable | Ensure Microsoft Word (Windows) or LibreOffice (`soffice`) is installed. DOCX and XLSX downloads always work independently. |
