"""Export services: PDF rendering (MS Word COM / LibreOffice), Vulnerability Summary XLSX, and OWASP Summary XLSX."""

from pathlib import Path
import shutil
import subprocess
from typing import Dict, List, Optional

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from ..schemas import FindingItem, OwaspCategorySummary, ReportMetadataInput, SeverityStats


SEV_HEX = {
    "Critical": ("C00000", "FFFFFF"),
    "High": ("FF0000", "FFFFFF"),
    "Medium": ("FFC000", "000000"),
    "Low": ("00B0F0", "000000"),
    "Informational": ("7030A0", "FFFFFF"),
}


def convert_docx_to_pdf(docx_path: Path, pdf_path: Path) -> Optional[Path]:
    """
    Convert DOCX to PDF using an isolated Microsoft Word COM subprocess on Windows
    or LibreOffice soffice if available. Returns pdf_path on success, None if unavailable.
    """
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Try Microsoft Word COM in an isolated STA subprocess (avoids AnyIO thread COM crashes)
    word_script = (
        "import sys, pythoncom, win32com.client\n"
        "pythoncom.CoInitialize()\n"
        "word = doc = None\n"
        "try:\n"
        "    word = win32com.client.DispatchEx('Word.Application')\n"
        "    word.Visible = False\n"
        "    word.DisplayAlerts = 0\n"
        "    doc = word.Documents.Open(sys.argv[1], ReadOnly=True)\n"
        "    doc.SaveAs(sys.argv[2], FileFormat=17)\n"
        "finally:\n"
        "    if doc is not None:\n"
        "        try: doc.Close(SaveChanges=False)\n"
        "        except Exception: pass\n"
        "    if word is not None:\n"
        "        try: word.Quit(SaveChanges=False)\n"
        "        except Exception: pass\n"
        "    pythoncom.CoUninitialize()\n"
    )
    try:
        import sys
        res = subprocess.run(
            [sys.executable, "-c", word_script, str(docx_path.resolve()), str(pdf_path.resolve())],
            timeout=45,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if res.returncode == 0 and pdf_path.exists() and pdf_path.stat().st_size > 0:
            return pdf_path
    except Exception:
        pass

    # 2. Fallback to LibreOffice soffice
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(pdf_path.parent), str(docx_path)],
                check=True,
                timeout=60,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            generated_pdf = pdf_path.parent / f"{docx_path.stem}.pdf"
            if generated_pdf.exists():
                if generated_pdf != pdf_path:
                    generated_pdf.replace(pdf_path)
                return pdf_path
        except Exception:
            pass

    return None


def generate_vulnerability_summary_xlsx(
    output_path: Path,
    meta: ReportMetadataInput,
    findings: List[FindingItem],
    stats: SeverityStats,
) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Vulnerability Summary"

    header_fill = PatternFill("solid", fgColor="1F4E79")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    ws.append([f"CERT-In VAPT Vulnerability Summary – {meta.customer_name} ({meta.application_name})"])
    ws.append([f"Category: {meta.assessment_category} | Methodology: {meta.testing_methodology} | Report Date: {meta.report_date}"])
    ws.append([])

    headers = [
        "S.No",
        "Finding ID",
        "Vulnerability Name",
        "Severity",
        "Affected Asset",
        "CVE/CWE",
        "OWASP Mapping",
        "Screenshots",
        "Observation",
        "Impact",
        "Recommendation",
        "References",
    ]
    ws.append(headers)
    hdr_row = ws.max_row
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=hdr_row, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for f in findings:
        owasp_str = "; ".join(f"{m.code} {m.name}" for m in f.owasp_mappings)
        ws.append([
            f.serial_number,
            f.finding_id,
            f.title,
            f.severity or "Unclassified",
            f.affected_asset,
            f.cve_cwe,
            owasp_str,
            len(f.screenshots),
            f.observation,
            f.impact,
            f.recommendation,
            "\n".join(f.references),
        ])
        r_idx = ws.max_row
        sev_cell = ws.cell(row=r_idx, column=4)
        bg, fg = SEV_HEX.get(f.severity or "", ("E2E8F0", "000000"))
        sev_cell.fill = PatternFill("solid", fgColor=bg)
        sev_cell.font = Font(color=fg, bold=True)
        for c in range(1, len(headers) + 1):
            ws.cell(row=r_idx, column=c).alignment = Alignment(vertical="top", wrap_text=True)

    # Sheet 2: Severity Statistics
    ws2 = wb.create_sheet("Severity Statistics")
    ws2.append(["Severity", "Count", "Percentage (%)"])
    for col_idx in range(1, 4):
        ws2.cell(row=1, column=col_idx).fill = header_fill
        ws2.cell(row=1, column=col_idx).font = header_font

    for sev in ("Critical", "High", "Medium", "Low", "Informational"):
        cnt = getattr(stats, sev)
        pct = stats.percentages.get(sev, 0.0)
        ws2.append([sev, cnt, pct])
    ws2.append(["Total", stats.total, 100.0 if stats.total > 0 else 0.0])

    for sheet in (ws, ws2):
        for col in sheet.columns:
            max_len = max((len(str(cell.value or "")) for cell in col), default=12)
            sheet.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 48)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(output_path))
    return output_path


def generate_owasp_summary_xlsx(
    output_path: Path,
    meta: ReportMetadataInput,
    owasp_summary: List[OwaspCategorySummary],
) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "OWASP Assessment"

    header_fill = PatternFill("solid", fgColor="1F4E79")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    ws.append([f"OWASP Assessment Summary – {meta.customer_name} ({meta.application_name})"])
    ws.append([f"Category: {meta.assessment_category} | Methodology: {meta.testing_methodology}"])
    ws.append([])

    headers = ["#", "Code", "Category Name", "Standard", "Edition", "Application Status", "Mapped Findings", "Justification"]
    ws.append(headers)
    hdr_row = ws.max_row
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=hdr_row, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for item in owasp_summary:
        ws.append([
            item.number,
            item.code,
            item.name,
            item.standard,
            item.edition,
            item.status,
            ", ".join(item.mapped_finding_ids) or "-",
            item.justification,
        ])
        r_idx = ws.max_row
        st_cell = ws.cell(row=r_idx, column=6)
        if item.status.startswith("Unsafe"):
            st_cell.font = Font(color="C00000", bold=True)
        elif item.status.startswith("Safe"):
            st_cell.font = Font(color="107C10", bold=True)

    for col in ws.columns:
        max_len = max((len(str(cell.value or "")) for cell in col), default=12)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 52)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(output_path))
    return output_path
