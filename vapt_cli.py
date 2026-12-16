#!/usr/bin/env python3
"""
Cross-platform CLI for VAPT Report Generator (Kali Linux / Linux / macOS / Windows).
Allows generating VAPT DOCX/PDF/XLSX reports, analyzing POC documents, managing the 6 templates,
and launching the web server directly from the terminal.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"


def _maybe_reexec_in_venv() -> None:
    """Use the project's .venv interpreter automatically when available."""
    if os.environ.get("VAPT_VENV_REEXEC") == "1":
        return
    venv_py = (
        ROOT_DIR / ".venv" / "Scripts" / "python.exe"
        if os.name == "nt"
        else ROOT_DIR / ".venv" / "bin" / "python"
    )
    if venv_py.exists() and Path(sys.executable).resolve() != venv_py.resolve():
        env = os.environ.copy()
        env["VAPT_VENV_REEXEC"] = "1"
        rc = subprocess.call([str(venv_py), str(Path(__file__).resolve()), *sys.argv[1:]], env=env)
        raise SystemExit(rc)


_maybe_reexec_in_venv()

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from app.database import Base, ReportTemplate, SessionLocal, engine
    from app.schemas import ReportMetadataInput
    from app.security import sanitize_filename_part, validate_docx_bytes
    from app.services.caption_engine import assign_figure_captions
    from app.services.docx_generator import generate_vapt_docx_report
    from app.services.export_service import (
        convert_docx_to_pdf,
        generate_owasp_summary_xlsx,
        generate_vulnerability_summary_xlsx,
    )
    from app.services.observation_generator import enrich_finding_content, ensure_vulnerability_kb_seeded
    from app.services.owasp_mapper import build_owasp_assessment_summary
    from app.services.poc_extractor import extract_poc_documents
    from app.services.qa_engine import run_report_qa
    from app.services.severity_engine import compute_severity_stats, sort_findings_by_severity
    from app.services.template_manager import (
        ensure_six_templates_seeded,
        replace_template_file,
        resolve_template_key,
    )
except ModuleNotFoundError as exc:
    print(f"\n[ERROR] Missing Python dependency: {exc}")
    print("Run first-time setup before using vapt_cli.py:")
    print("  Windows    : double-click start.bat (or run: python -m venv .venv && .venv\\Scripts\\pip install -r backend\\requirements.txt)")
    print("  Kali/Linux : ./start-linux-kali.sh (or run: python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt)\n")
    raise SystemExit(1)


CATEGORY_ALIASES = {
    "web": "Web Application Security Testing",
    "web application security testing": "Web Application Security Testing",
    "mobile": "Mobile Application Security Testing",
    "mobile application security testing": "Mobile Application Security Testing",
    "api": "API Security Testing",
    "api security testing": "API Security Testing",
}

METHODOLOGY_ALIASES = {
    "blackbox": "Black Box",
    "black-box": "Black Box",
    "black": "Black Box",
    "black box": "Black Box",
    "greybox": "Grey Box",
    "grey-box": "Grey Box",
    "graybox": "Grey Box",
    "grey": "Grey Box",
    "grey box": "Grey Box",
    "ios": "iOS",
    "android": "Android",
}


def _normalize_category(val: str) -> str:
    key = (val or "").strip().lower()
    if key not in CATEGORY_ALIASES:
        raise SystemExit(f"Unsupported category '{val}'. Use: web, mobile, or api.")
    return CATEGORY_ALIASES[key]


def _normalize_methodology(val: str) -> str:
    key = (val or "").strip().lower()
    if key not in METHODOLOGY_ALIASES:
        raise SystemExit(f"Unsupported methodology '{val}'. Use: blackbox | greybox (Web/API) or ios | android (Mobile).")
    return METHODOLOGY_ALIASES[key]


def _init_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    ensure_six_templates_seeded(db)
    ensure_vulnerability_kb_seeded(db)
    return db


def cmd_analyze(args):
    category = _normalize_category(args.category)
    db = _init_db()
    try:
        files = []
        for p_str in args.poc:
            p = Path(p_str)
            if not p.exists():
                raise SystemExit(f"POC file not found: {p}")
            raw = p.read_bytes()
            validate_docx_bytes(raw, p.name)
            files.append((p.name, raw))

        res = extract_poc_documents(files, default_url=args.url or "")
        findings = res["findings"]
        for f in findings:
            enrich_finding_content(f, category, args.url or "", db, owasp_edition=args.owasp_edition)
        findings = sort_findings_by_severity(findings)
        findings = assign_figure_captions(findings)
        stats = compute_severity_stats(findings)

        if args.json:
            print(json.dumps({
                "findings": [f.model_dump(exclude={"screenshots": {"__all__": {"data_base64"}}}) for f in findings],
                "severity_stats": stats.model_dump(),
                "warnings": res["warnings"],
            }, indent=2))
            return

        print(f"\nAnalyzed {len(files)} POC file(s) -> {len(findings)} finding(s) | Overall Risk: {stats.overall_risk}")
        print("-" * 88)
        for f in findings:
            sev = f.severity or "MISSING"
            print(f"[{f.serial_number}] ({sev:13s}) {f.title} | Screenshots: {len(f.screenshots)}")
        if res["warnings"]:
            print("\nWarnings:")
            for w in res["warnings"]:
                print(f"  * {w}")
    finally:
        db.close()


def cmd_generate(args):
    category = _normalize_category(args.category)
    methodology = _normalize_methodology(args.methodology)
    db = _init_db()
    try:
        tkey = resolve_template_key(category, methodology)
        tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == tkey).first()
        if not tmpl or not Path(tmpl.file_path).exists():
            raise SystemExit(f"Required template '{tkey}' is missing. Upload it via 'templates replace'.")

        files = []
        for p_str in args.poc:
            p = Path(p_str)
            if not p.exists():
                raise SystemExit(f"POC file not found: {p}")
            raw = p.read_bytes()
            validate_docx_bytes(raw, p.name)
            files.append((p.name, raw))

        extracted = extract_poc_documents(files, default_url=args.url or "")
        findings = extracted["findings"]
        if not findings:
            raise SystemExit("No findings extracted from supplied POC document(s).")

        default_asset = args.url or extracted["extracted_metadata"].get("application_url", "")
        for f in findings:
            enrich_finding_content(f, category, default_asset, db, owasp_edition=args.owasp_edition)
            if f.severity is None:
                if args.default_missing_severity:
                    f.severity = args.default_missing_severity  # type: ignore[assignment]
                else:
                    raise SystemExit(
                        f"Missing severity for '{f.title}'. Pass --default-missing-severity or set severity in POC DOCX."
                    )

        findings = sort_findings_by_severity(findings)
        findings = assign_figure_captions(findings)
        stats = compute_severity_stats(findings)
        owasp_summary = build_owasp_assessment_summary(findings, category, edition=args.owasp_edition)

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        report_date = args.report_date or today
        meta = ReportMetadataInput(
            customer_name=args.customer,
            application_name=args.app,
            application_url=default_asset,
            document_id=args.document_id or "",
            assessment_category=category,  # type: ignore[arg-type]
            testing_methodology=methodology,  # type: ignore[arg-type]
            assessment_start_date=args.start_date or report_date,
            assessment_end_date=args.end_date or report_date,
            report_date=report_date,
            report_version=args.version,
            prepared_by=args.prepared_by,
            reviewed_by=args.reviewed_by or "",
            scope_notes=args.scope or "",
            owasp_edition=args.owasp_edition,
        )

        cat_part = "WebApplication" if category.startswith("Web") else "MobileApplication" if category.startswith("Mobile") else "API"
        meth_part = methodology.replace(" ", "")
        base_name = (
            f"{sanitize_filename_part(meta.customer_name)}_{sanitize_filename_part(meta.application_name)}_"
            f"{cat_part}_{meth_part}_VAPT_Report_{report_date.replace('.', '-').replace('/', '-')}"
        )
        out_dir = Path(args.output)
        out_dir.mkdir(parents=True, exist_ok=True)
        docx_path = out_dir / f"{base_name}.docx"

        generate_vapt_docx_report(
            template_path=Path(tmpl.file_path),
            output_path=docx_path,
            meta=meta,
            findings=findings,
            owasp_summary=owasp_summary,
            report_code="",
        )
        qa = run_report_qa(docx_path, meta, findings, owasp_summary)

        print(f"\nGenerated DOCX : {docx_path}")
        print(f"Template Used  : {tmpl.filename} (v{tmpl.version})")
        print(f"Findings Total : {stats.total} (Critical={stats.Critical}, High={stats.High}, Medium={stats.Medium}, Low={stats.Low}, Info={stats.Informational})")
        print(f"QA Score       : {qa.readiness_score}% ({'PASS' if qa.passed else 'WARNINGS'})")

        if args.xlsx:
            s_xlsx = out_dir / f"{base_name}_Vulnerability_Summary.xlsx"
            o_xlsx = out_dir / f"{base_name}_OWASP_Summary.xlsx"
            generate_vulnerability_summary_xlsx(s_xlsx, meta, findings, stats)
            generate_owasp_summary_xlsx(o_xlsx, meta, owasp_summary)
            print(f"Vuln XLSX      : {s_xlsx}")
            print(f"OWASP XLSX     : {o_xlsx}")

        if args.pdf:
            pdf_path = out_dir / f"{base_name}.pdf"
            rendered = convert_docx_to_pdf(docx_path, pdf_path)
            if rendered:
                print(f"Rendered PDF   : {rendered}")
            else:
                print("PDF Render     : Skipped (LibreOffice / MS Word not available on this host)")
    finally:
        db.close()


def cmd_templates(args):
    db = _init_db()
    try:
        if args.t_action == "list":
            for t in db.query(ReportTemplate).order_by(ReportTemplate.id.asc()).all():
                avail = "AVAILABLE" if Path(t.file_path).exists() else "MISSING"
                print(f"{t.template_key:16s} | v{t.version:6s} | {avail:9s} | {t.filename}")
        elif args.t_action == "replace":
            p = Path(args.file)
            if not p.exists():
                raise SystemExit(f"Template file not found: {p}")
            updated = replace_template_file(
                db=db,
                template_key=args.key,
                raw_bytes=p.read_bytes(),
                original_filename=p.name,
                uploaded_by="cli",
                strip_logos=args.strip_logos,
                notes=args.notes or "CLI template update",
            )
            print(f"Updated {updated.template_key} -> v{updated.version} ({updated.filename})")
    finally:
        db.close()


def _open_browser_when_ready(host: str, port: int) -> None:
    """Poll /api/health until the server responds, then open the browser."""
    connect_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    base_url = f"http://{connect_host}:{port}"
    health_url = f"{base_url}/api/health"
    for _ in range(60):
        time.sleep(0.5)
        try:
            with urllib.request.urlopen(health_url, timeout=1) as resp:
                if resp.status == 200:
                    webbrowser.open(base_url)
                    return
        except Exception:
            continue


def cmd_serve(args):
    import uvicorn
    if args.open:
        threading.Thread(
            target=_open_browser_when_ready,
            args=(args.host, args.port),
            daemon=True,
        ).start()
    uvicorn.run("app.main:app", host=args.host, port=args.port, reload=False)


def main():
    parser = argparse.ArgumentParser(
        prog="vapt_cli.py",
        description="VAPT Report Generator CLI (Kali Linux / Linux / macOS / Windows)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_an = sub.add_parser("analyze", help="Extract and inspect findings from POC DOCX file(s)")
    p_an.add_argument("--category", required=True, help="web | mobile | api")
    p_an.add_argument("--poc", nargs="+", required=True, help="Path(s) to POC .docx file(s)")
    p_an.add_argument("--url", default="", help="Default target URL")
    p_an.add_argument("--owasp-edition", default=None, help="Optional OWASP edition (2025, 2021, 2024, 2023)")
    p_an.add_argument("--json", action="store_true", help="Output JSON")
    p_an.set_defaults(func=cmd_analyze)

    p_gen = sub.add_parser("generate", help="Generate VAPT report from POC DOCX file(s)")
    p_gen.add_argument("--category", required=True, help="web | mobile | api")
    p_gen.add_argument("--methodology", required=True, help="blackbox | greybox (Web/API) or ios | android (Mobile)")
    p_gen.add_argument("--customer", required=True, help="Customer Name")
    p_gen.add_argument("--app", required=True, help="Application Name")
    p_gen.add_argument("--poc", nargs="+", required=True, help="Path(s) to POC .docx file(s)")
    p_gen.add_argument("--url", default="", help="Application / API Base URL")
    p_gen.add_argument("--document-id", default="", help="Optional Document ID (left empty if omitted)")
    p_gen.add_argument("--scope", default="", help="Optional Engagement Scope text (left empty if omitted)")
    p_gen.add_argument("--start-date", default="", help="Assessment Start Date")
    p_gen.add_argument("--end-date", default="", help="Assessment End Date")
    p_gen.add_argument("--report-date", default="", help="Report Release Date")
    p_gen.add_argument("--version", default="1.0", help="Report Version")
    p_gen.add_argument("--prepared-by", default="Security Assessment Team", help="Prepared By")
    p_gen.add_argument("--reviewed-by", default="", help="Reviewed By (optional)")
    p_gen.add_argument("--owasp-edition", default=None, help="OWASP edition override")
    p_gen.add_argument("--default-missing-severity", choices=["Critical", "High", "Medium", "Low", "Informational"], default=None)
    p_gen.add_argument("--output", default="./output", help="Output directory")
    p_gen.add_argument("--pdf", action="store_true", help="Also convert report to PDF (LibreOffice / MS Word)")
    p_gen.add_argument("--xlsx", action="store_true", help="Also export Vulnerability & OWASP XLSX summaries")
    p_gen.set_defaults(func=cmd_generate)

    p_tpl = sub.add_parser("templates", help="List or replace the 6 VAPT templates")
    tpl_sub = p_tpl.add_subparsers(dest="t_action", required=True)
    tpl_sub.add_parser("list", help="List all 6 templates")
    p_rep = tpl_sub.add_parser("replace", help="Replace one template slot")
    p_rep.add_argument("--key", required=True, choices=["web_blackbox", "web_greybox", "mobile_ios", "mobile_android", "api_blackbox", "api_greybox"])
    p_rep.add_argument("--file", required=True, help="Path to new .docx template")
    p_rep.add_argument("--strip-logos", action="store_true", help="Strip header/cover logos & vendor text")
    p_rep.add_argument("--notes", default="", help="Version notes")
    p_tpl.set_defaults(func=cmd_templates)

    p_srv = sub.add_parser("serve", help="Start the Web Dashboard & REST API")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8000)
    p_srv.add_argument("--open", action="store_true", help="Open browser once server is ready")
    p_srv.set_defaults(func=cmd_serve)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
