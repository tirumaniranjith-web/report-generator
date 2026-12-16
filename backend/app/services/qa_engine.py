"""Report Quality Assurance Engine: verifies OOXML integrity, hyperlinks, bookmarks, figures, images, and statistics."""

from pathlib import Path
from typing import List
import zipfile

from docx import Document
from lxml import etree

from ..schemas import FindingItem, OwaspCategorySummary, QACheckItem, QAResult, ReportMetadataInput
from ..security import safe_xml_parser
from .severity_engine import SEVERITY_ORDER, compute_severity_stats


def run_report_qa(
    docx_path: Path,
    meta: ReportMetadataInput,
    findings: List[FindingItem],
    owasp_summary: List[OwaspCategorySummary],
) -> QAResult:
    checks: List[QACheckItem] = []

    def add_check(name: str, category: str, passed: bool, severity: str, msg: str):
        checks.append(
            QACheckItem(
                check_name=name,
                category=category,
                passed=passed,
                severity=severity,  # type: ignore[arg-type]
                message=msg,
            )
        )

    # 1. File exists & valid ZIP/DOCX
    exists = docx_path.exists() and docx_path.stat().st_size > 0
    add_check("Generated DOCX Exists", "Document", exists, "critical", "Generated DOCX exists and is non-empty." if exists else "Generated DOCX file missing.")
    if not exists:
        return QAResult(passed=False, readiness_score=0, critical_failures=1, warnings_count=0, checks=checks, warnings=["Generated DOCX missing."])

    doc = Document(str(docx_path))
    stats = compute_severity_stats(findings)

    # 2. Metadata checks
    full_text = "\n".join(p.text for p in doc.paragraphs)
    for tbl in doc.tables:
        for r in tbl.rows:
            full_text += "\n" + " ".join(c.text for c in r.cells)

    has_customer = meta.customer_name.lower() in full_text.lower()
    has_app = meta.application_name.lower() in full_text.lower()
    no_cust_placeholder = "CUSTNAME" not in full_text and "APPNAME" not in full_text
    add_check("Customer & Application Populated", "Metadata", has_customer and has_app, "critical", "Customer and application names verified in report." if (has_customer and has_app) else "Customer or application name missing in report.")
    add_check("No Unresolved Placeholders", "Metadata", no_cust_placeholder, "critical", "No CUSTNAME/APPNAME template placeholders left." if no_cust_placeholder else "Unresolved CUSTNAME/APPNAME placeholder found.")

    # 3. Severity ordering check
    sev_ranks = [SEVERITY_ORDER.get(f.severity, 99) if f.severity else 99 for f in findings]
    is_sorted = sev_ranks == sorted(sev_ranks)
    add_check("Severity-Wise Ordering", "Findings", is_sorted, "warning", "Findings ordered Critical -> High -> Medium -> Low -> Informational." if is_sorted else "Findings are not strictly severity-sorted (manual order or missing severity).")

    all_have_sev = all(f.severity is not None for f in findings)
    add_check("All Severities Assigned", "Findings", all_have_sev, "critical", "All findings have valid severity classifications." if all_have_sev else "One or more findings are missing a severity classification.")

    # 4. Executive Summary table verification + hyperlinks
    exec_tbl = next((t for t in doc.tables if t.rows and "Observation/ Vulnerability title" in " ".join(c.text for c in t.rows[0].cells)), None)
    add_check("Executive Summary Table Present", "Structure", exec_tbl is not None, "critical", "Executive Summary table verified." if exec_tbl is not None else "Executive Summary table missing.")

    parser = safe_xml_parser()
    with zipfile.ZipFile(docx_path, "r") as z:
        doc_xml = z.read("word/document.xml")
        rels_xml = z.read("word/_rels/document.xml.rels")
        media_files = {n for n in z.namelist() if n.startswith("word/media/")}

    root = etree.fromstring(doc_xml, parser=parser)
    rels_root = etree.fromstring(rels_xml, parser=parser)

    # Collect all bookmark names
    bookmarks = {
        el.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}name")
        for el in root.xpath('.//*[local-name()="bookmarkStart"]')
    }
    # Collect all internal VAPT hyperlink anchors (excluding legacy Word _Toc TOC anchors)
    anchors = [
        el.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}anchor")
        for el in root.xpath('.//*[local-name()="hyperlink"]')
        if el.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}anchor")
    ]
    vapt_anchors = [a for a in anchors if a.startswith("vapt_")]

    expected_bms = {f.bookmark_name for f in findings}
    all_bms_present = expected_bms.issubset(bookmarks)
    all_links_valid = all(a in bookmarks for a in vapt_anchors) and expected_bms.issubset(set(vapt_anchors))
    add_check(
        "Internal Bookmarks Present",
        "Navigation",
        all_bms_present,
        "critical",
        f"All {len(expected_bms)} detailed observation bookmarks verified." if all_bms_present else f"Missing bookmarks: {expected_bms - bookmarks}",
    )
    add_check(
        "Clickable Serial Number Hyperlinks Valid",
        "Navigation",
        all_links_valid,
        "critical",
        f"All {len(expected_bms)} clickable summary hyperlinks resolve to valid observation bookmarks." if all_links_valid else "One or more summary serial number hyperlinks do not resolve to a valid bookmark.",
    )

    # 5. Detailed observations count & screenshot / figure caption checks
    obs_tables = [
        t
        for t in doc.tables
        if len(t.columns) == 2
        and len(t.rows) >= 8
        and any("observation / vulnerability title" in r.cells[0].text.strip().lower() for r in t.rows[:4])
    ]
    obs_count_ok = len(obs_tables) == len(findings)
    add_check("Detailed Observations Count Matches", "Findings", obs_count_ok, "critical", f"{len(obs_tables)} detailed observation tables match {len(findings)} findings." if obs_count_ok else f"Mismatch: {len(obs_tables)} tables vs {len(findings)} findings.")

    # Verify every blip rId in document.xml resolves to an existing image in word/media/
    rel_map = {
        el.attrib.get("Id"): el.attrib.get("Target")
        for el in rels_root
        if el.attrib.get("Id")
    }
    broken_imgs = []
    for blip in root.xpath('.//*[local-name()="blip"]'):
        rid = blip.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        if rid:
            target = rel_map.get(rid, "")
            zip_target = f"word/{target}" if not target.startswith("word/") else target
            if zip_target not in media_files:
                broken_imgs.append(rid)
    add_check("Zero Broken Images", "Evidence", len(broken_imgs) == 0, "critical", "All embedded screenshots and icons verified inside DOCX archive." if not broken_imgs else f"Broken image references: {broken_imgs}")

    # Verify Fig X.Y captions present for all screenshots
    expected_captions = [s.caption for f in findings for s in f.screenshots if s.caption]
    captions_ok = all(cap in full_text for cap in expected_captions)
    add_check("Figure Captions Synchronized", "Evidence", captions_ok, "critical", f"All {len(expected_captions)} Fig X.Y captions verified in detailed observations." if captions_ok else "One or more expected figure captions missing in DOCX.")

    # 6. OWASP Assessment checks
    owasp_tbl = next(
        (
            t
            for t in doc.tables
            if t.rows
            and (
                "Application Status" in " ".join(c.text for c in t.rows[0].cells)
                or "Web Service Status" in " ".join(c.text for c in t.rows[0].cells)
            )
        ),
        None,
    )
    add_check("OWASP Assessment Table Present", "OWASP", owasp_tbl is not None and len(owasp_tbl.rows) >= 2, "critical", "OWASP category assessment table populated." if owasp_tbl is not None else "OWASP Assessment table missing.")

    # 7. Template preservation check (no accidental header Tata/Interglobe logos)
    hdr_imgs = 0
    for sec in doc.sections:
        for hf in (sec.header, sec.first_page_header, sec.even_page_header):
            for p in hf.paragraphs:
                hdr_imgs += len(p._element.xpath('.//*[local-name()="blip"] | .//*[local-name()="imagedata"]'))
    add_check("Header Branding Clean", "Template", hdr_imgs == 0, "warning", "Headers clean with zero legacy customer/vendor logos." if hdr_imgs == 0 else f"Detected {hdr_imgs} image(s) in headers.")

    critical_failures = sum(1 for c in checks if not c.passed and c.severity == "critical")
    warnings = [c.message for c in checks if not c.passed and c.severity == "warning"]
    total_checks = len(checks)
    passed_checks = sum(1 for c in checks if c.passed)
    score = int(round((passed_checks / total_checks) * 100)) if total_checks else 0

    return QAResult(
        passed=(critical_failures == 0),
        readiness_score=score,
        critical_failures=critical_failures,
        warnings_count=len(warnings),
        checks=checks,
        warnings=warnings,
    )
