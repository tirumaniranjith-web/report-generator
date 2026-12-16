"""Comprehensive End-to-End Tests for VAPT Report Generator."""

import io
from pathlib import Path
import struct
import zipfile
import zlib

from docx import Document
from fastapi.testclient import TestClient
from lxml import etree
import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app


REAL_POC_PATH = Path(
    r"C:\Users\Admin\.gemini\antigravity\brain\c827d253-4ca2-46e0-a82a-19d89a7ca65e\.user_uploaded\media_1797397685440_bb1a5694.docx"
)


def _make_png_bytes(rgb=(220, 40, 40), size=32) -> bytes:
    raw = b"".join(b"\x00" + bytes(list(rgb) * size) for _ in range(size))

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _build_synthetic_poc(items) -> bytes:
    """Build a synthetic POC DOCX given [(title, severity_line, num_screenshots), ...]."""
    doc = Document()
    png1 = _make_png_bytes((200, 30, 30))
    png2 = _make_png_bytes((30, 120, 220))
    for title, sev_line, n_shots in items:
        doc.add_paragraph(f"Vulnerability Name: {title}")
        if sev_line:
            doc.add_paragraph(sev_line)
        for i in range(n_shots):
            if n_shots > 1:
                doc.add_paragraph("Request Evidence" if i == 0 else "Response Evidence")
            p = doc.add_paragraph()
            p.add_run().add_picture(io.BytesIO(png1 if i == 0 else png2))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_rbac_and_security_guards(client: TestClient):
    # Direct access works without Authorization headers
    r_direct = client.get("/api/dashboard/stats")
    assert r_direct.status_code == 200
    r_direct_templates = client.get("/api/templates")
    assert r_direct_templates.status_code == 200
    assert len(r_direct_templates.json()) == 6

    analyst_hdrs = _login(client, "analyst", "Analyst@VAPT2026")
    admin_hdrs = _login(client, "admin", "Admin@VAPT2026")

    # Analyst cannot replace templates (admin-only)
    fake_docx = _build_synthetic_poc([("Test", "Severity: Low", 1)])
    r_forbid = client.post(
        "/api/templates/web_blackbox/replace",
        headers=analyst_hdrs,
        files={"file": ("test.docx", fake_docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert r_forbid.status_code == 403

    # Non-DOCX or corrupted archive rejected
    r_bad_ext = client.post(
        "/api/poc/analyze",
        headers=admin_hdrs,
        data={"assessment_category": "Web Application Security Testing", "testing_methodology": "Black Box"},
        files=[("files", ("evil.exe", b"MZ...", "application/octet-stream"))],
    )
    assert r_bad_ext.status_code == 400

    # XXE doctype rejected inside DOCX
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<?xml version='1.0'?><Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>")
        z.writestr("word/document.xml", "<!DOCTYPE foo [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]><root/>")
    r_xxe = client.post(
        "/api/poc/analyze",
        headers=admin_hdrs,
        data={"assessment_category": "Web Application Security Testing", "testing_methodology": "Black Box"},
        files=[("files", ("xxe.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))],
    )
    assert r_xxe.status_code == 400


@pytest.mark.parametrize(
    "category,methodology,expected_key",
    [
        ("Web Application Security Testing", "Black Box", "web_blackbox"),
        ("Web Application Security Testing", "Grey Box", "web_greybox"),
        ("Mobile Application Security Testing", "iOS", "mobile_ios"),
        ("Mobile Application Security Testing", "Android", "mobile_android"),
        ("API Security Testing", "Black Box", "api_blackbox"),
        ("API Security Testing", "Grey Box", "api_greybox"),
    ],
)
def test_all_six_workflows_end_to_end(client: TestClient, category: str, methodology: str, expected_key: str):
    hdrs = _login(client, "admin", "Admin@VAPT2026")

    # 1. Verify automatic template resolution
    res_t = client.get(
        "/api/templates/resolve",
        params={"assessment_category": category, "testing_methodology": methodology},
        headers=hdrs,
    )
    assert res_t.status_code == 200, res_t.text
    tdata = res_t.json()
    assert tdata["template_key"] == expected_key
    assert tdata["is_available"] is True
    assert tdata["preview"]["header_logo_count"] == 0

    # 2. Pick appropriate POC findings for Web/Mobile/API (use real POC for Web Black Box!)
    if expected_key == "web_blackbox" and REAL_POC_PATH.exists():
        poc_bytes = REAL_POC_PATH.read_bytes()
        poc_name = REAL_POC_PATH.name
    elif category.startswith("Mobile"):
        poc_bytes = _build_synthetic_poc([
            ("Insecure Local Data Storage", "Severity: High", 2),
            ("Missing SSL Pinning", "Severity: Medium", 1),
            ("Debuggable Flag Enabled", "Severity: Low", 1),
        ])
        poc_name = "mobile_poc.docx"
    elif category.startswith("API"):
        poc_bytes = _build_synthetic_poc([
            ("Broken Object Level Authorization (BOLA)", "Severity: Critical", 2),
            ("Missing Rate Limiting", "Severity: Medium", 1),
            ("Server Version Disclosed", "Severity: Informational", 1),
        ])
        poc_name = "api_poc.docx"
    else:
        poc_bytes = _build_synthetic_poc([
            ("SQL Injection", "Severity: Critical", 2),
            ("Weak Password Policy", "Severity: Medium", 1),
            ("Missing Security Headers", "Severity: Low", 1),
        ])
        poc_name = "web_grey_poc.docx"

    # 3. Analyze POC
    res_an = client.post(
        "/api/poc/analyze",
        headers=hdrs,
        data={
            "assessment_category": category,
            "testing_methodology": methodology,
            "application_url": "https://target.example.com",
        },
        files=[("files", (poc_name, poc_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))],
    )
    assert res_an.status_code == 200, res_an.text
    an = res_an.json()
    findings = an["findings"]
    owasp_summary = an["owasp_summary"]
    assert len(findings) >= 3

    # Verify OWASP rule: never auto-marked Safe just because absent
    assert all(not o["status"].startswith("Safe") for o in owasp_summary)

    # 4. Generate report
    meta = {
        "customer_name": "AcmeCorp",
        "application_name": f"App_{expected_key}",
        "application_url": "https://target.example.com",
        "assessment_category": category,
        "testing_methodology": methodology,
        "assessment_start_date": "2026-12-10",
        "assessment_end_date": "2026-12-16",
        "report_date": "2026-12-16",
        "report_version": "1.0",
        "prepared_by": "AppSec Team",
        "reviewed_by": "Principal Reviewer",
    }
    res_gen = client.post(
        "/api/reports/generate",
        headers=hdrs,
        json={"metadata": meta, "findings": findings, "owasp_summary": owasp_summary, "approved": True},
    )
    assert res_gen.status_code == 200, res_gen.text
    gen = res_gen.json()
    assert gen["qa_result"]["passed"] is True
    assert gen["qa_result"]["readiness_score"] == 100
    assert "_VAPT_Report_" in gen["docx_filename"]
    assert "certin" not in gen["docx_filename"].lower()

    # 5. Download DOCX and XLSX exports & inspect DOCX XML
    dl_docx = client.get(f"/api/reports/{gen['id']}/download/docx", headers=hdrs)
    assert dl_docx.status_code == 200
    assert dl_docx.content.startswith(b"PK\x03\x04")

    with zipfile.ZipFile(io.BytesIO(dl_docx.content)) as z:
        doc_xml = z.read("word/document.xml")
        for part_name in [n for n in z.namelist() if n.startswith(("word/footer", "word/header", "docProps/"))]:
            part_low = z.read(part_name).lower()
            for leaked in (b"cert-in", b"tata", b"somany", b"victor", b"aishwarya", b"playtop", b"ewaybill"):
                assert leaked not in part_low, f"Leaked {leaked!r} in {part_name} for {expected_key}"
        for leaked in (b"cert-in", b"tata comm", b"somany", b"victor azariah", b"aishwarya", b"playtop", b"ewaybill"):
            assert leaked not in doc_xml.lower(), f"Leaked {leaked!r} in document.xml for {expected_key}"
        root = etree.fromstring(doc_xml)
        bms = {e.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}name") for e in root.iter() if e.tag.endswith("}bookmarkStart")}
        anchors = {e.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}anchor") for e in root.iter() if e.tag.endswith("}hyperlink")}
        for idx in range(1, len(findings) + 1):
            assert f"vapt_obs_{idx}" in bms
            assert f"vapt_obs_{idx}" in anchors
        assert "vapt_exec_summary" not in anchors

        # Verify Document ID & Scope stay empty when omitted, OWASP has names + Safe/Unsafe only,
        # Executive Summary has no Total row, S.No row exists in every Detailed Observation table,
        # zero noWrap breaks wrapping, chart1.xml matches severity counts, and page breaks isolate each finding
        gen_doc = Document(io.BytesIO(dl_docx.content))
        t1 = next(t for t in gen_doc.tables if t.rows and "Document Title" in t.rows[0].cells[0].text)
        doc_id_cell = next(r.cells[1].text.strip() for r in t1.rows if r.cells[0].text.strip() == "Document ID")
        assert doc_id_cell == ""
        t3 = next(t for t in gen_doc.tables if t.rows and "Asset Description" in " ".join(c.text for c in t.rows[0].cells))
        assert t3.rows[1].cells[-1].text.strip() == ""
        t_owasp = next(
            t for t in gen_doc.tables
            if t.rows and (
                "Application Status" in " ".join(c.text for c in t.rows[0].cells)
                or "Web Service Status" in " ".join(c.text for c in t.rows[0].cells)
            )
        )
        expected_unsafe = {
            o["name"].strip().lower()
            for o in owasp_summary
            if o["mapped_finding_ids"] or o["status"].startswith("Unsafe")
        }
        for r in t_owasp.rows[1:]:
            assert ":" not in r.cells[1].text
            st = r.cells[2].text.strip()
            assert st in ("Safe", "Unsafe")
            if r.cells[1].text.strip().lower() in expected_unsafe:
                assert st == "Unsafe"
            else:
                assert st == "Safe"
        t_exec = next(t for t in gen_doc.tables if t.rows and "Observation/ Vulnerability title" in " ".join(c.text for c in t.rows[0].cells))
        assert len(t_exec.rows) == len(findings) + 1
        assert t_exec.rows[-1].cells[0].text.strip() != "Total"
        assert not t_exec._tbl.xpath('.//*[local-name()="noWrap"]')

        obs_tables = [
            t for t in gen_doc.tables
            if len(t.columns) == 2 and len(t.rows) >= 8 and any("observation / vulnerability title" in r.cells[0].text.strip().lower() for r in t.rows[:4])
        ]
        assert len(obs_tables) == len(findings)
        for idx_o, ot in enumerate(obs_tables, start=1):
            assert ot.rows[0].cells[0].text.strip().lower().startswith("s.no")
            assert ot.rows[0].cells[1].text.strip() == str(idx_o)
            assert not ot._tbl.xpath('.//*[local-name()="noWrap"]')

        # Verify chart1.xml updated with active severity counts and zero deleted data-label overrides
        croot = etree.fromstring(z.read("word/charts/chart1.xml"))
        assert not croot.xpath('.//*[local-name()="dLbl"]/*[local-name()="delete" and @val="1"]')
        chart_vals = [int(v.text) for v in croot.xpath('.//*[local-name()="val"]//*[local-name()="numCache"]//*[local-name()="v"]')]
        assert sum(chart_vals) == len(findings)

        page_breaks = sum(
            1 for br in root.iter()
            if br.tag.endswith("}br") and br.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}type") == "page"
        )
        assert page_breaks >= len(findings)

    dl_xlsx = client.get(f"/api/reports/{gen['id']}/download/summary_xlsx", headers=hdrs)
    assert dl_xlsx.status_code == 200
    assert dl_xlsx.content.startswith(b"PK\x03\x04")


def test_edge_cases_missing_severity_duplicates_multi_poc_and_comparison(client: TestClient):
    hdrs = _login(client, "admin", "Admin@VAPT2026")

    poc1 = _build_synthetic_poc([
        ("Missing Security Headers", "Severity: Low", 1),
        ("SQL Injection", "Severity: Critical", 2),
        ("Unclassified Issue", "", 1),  # missing severity
    ])
    poc2 = _build_synthetic_poc([
        ("SQL Injection", "Severity: Critical", 1),  # duplicate
        ("Obscure XYZ Custom Flaw", "Severity: Informational", 1),  # ambiguous OWASP
    ])

    res_an = client.post(
        "/api/poc/analyze",
        headers=hdrs,
        data={"assessment_category": "Web Application Security Testing", "testing_methodology": "Black Box"},
        files=[
            ("files", ("part1.docx", poc1, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
            ("files", ("part2.docx", poc2, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
        ],
    )
    assert res_an.status_code == 200
    data = res_an.json()
    findings = data["findings"]
    assert len(findings) == 5
    # Critical SQL Injection sorted first with OWASP prefix and Fig 1.1, Fig 1.2 (since POC had descriptions)
    assert findings[0]["title"] == "Injection - SQL Injection"
    assert findings[0]["serial_number"] == 1
    assert [s["caption"] for s in findings[0]["screenshots"]] == [
        "Fig 1.1: Injection - SQL Injection – Request Evidence",
        "Fig 1.2: Injection - SQL Injection – Response Evidence",
    ]
    # Finding with 1 screenshot and NO figure description in POC must keep caption blank
    no_desc_finding = next(f for f in findings if "Missing Security Headers" in f["title"])
    assert no_desc_finding["screenshots"][0]["caption"] == ""
    # Duplicate and missing severity flagged
    assert any(f["is_duplicate"] for f in findings)
    assert any("Missing Severity" in f["review_flags"] for f in findings)

    # Attempting to generate with missing severity must fail
    r_fail = client.post(
        "/api/reports/generate",
        headers=hdrs,
        json={
            "metadata": {
                "customer_name": "EdgeCo",
                "application_name": "EdgeApp",
                "assessment_category": "Web Application Security Testing",
                "testing_methodology": "Black Box",
            },
            "findings": findings,
            "owasp_summary": data["owasp_summary"],
            "approved": True,
        },
    )
    assert r_fail.status_code == 400

    # Compare two existing reports from earlier parameterized tests
    reports = client.get("/api/reports", headers=hdrs).json()
    assert len(reports) >= 2
    cmp_res = client.post(
        "/api/comparison",
        headers=hdrs,
        json={"baseline_report_id": reports[1]["id"], "current_report_id": reports[0]["id"]},
    )
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    for item in cmp_data["closed_or_absent"]:
        assert "Requires Reassessment" in item["closure_status"]
