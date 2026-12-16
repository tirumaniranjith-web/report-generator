"""Report generation, QA validation, listing, preview, and DOCX/PDF/XLSX downloads."""

from datetime import datetime, timezone
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import GENERATED_DIR
from ..database import ReportRecord, ReportTemplate, User, dumps_json, get_db, loads_json
from ..schemas import GenerateReportRequest
from ..security import get_current_user, record_audit_log, sanitize_filename_part
from ..services.caption_engine import assign_figure_captions
from ..services.docx_generator import generate_certin_docx_report
from ..services.export_service import (
    convert_docx_to_pdf,
    generate_owasp_summary_xlsx,
    generate_vulnerability_summary_xlsx,
)
from ..services.owasp_mapper import build_owasp_assessment_summary
from ..services.qa_engine import run_report_qa
from ..services.severity_engine import compute_severity_stats, sort_findings_by_severity
from ..services.template_manager import resolve_template_key


router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("")
def list_reports(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(ReportRecord).order_by(ReportRecord.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "report_code": r.report_code,
            "customer_name": r.customer_name,
            "application_name": r.application_name,
            "application_url": r.application_url,
            "assessment_category": r.assessment_category,
            "testing_methodology": r.testing_methodology,
            "report_date": r.report_date,
            "report_version": r.report_version,
            "prepared_by": r.prepared_by,
            "reviewed_by": r.reviewed_by,
            "template_key": r.template_key,
            "template_version": r.template_version,
            "status": r.status,
            "severity_stats": loads_json(r.severity_stats_json, {}),
            "qa_result": loads_json(r.qa_result_json, {}),
            "docx_filename": r.docx_filename,
            "has_pdf": bool(r.pdf_path and Path(r.pdf_path).exists()),
            "has_summary_xlsx": bool(r.summary_xlsx_path and Path(r.summary_xlsx_path).exists()),
            "has_owasp_xlsx": bool(r.owasp_xlsx_path and Path(r.owasp_xlsx_path).exists()),
            "created_by": r.created_by,
            "created_at": r.created_at.isoformat() if r.created_at else "",
        }
        for r in rows
    ]


@router.get("/{report_id}")
def get_report_detail(report_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    r = db.query(ReportRecord).filter(ReportRecord.id == report_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found.")
    return {
        "id": r.id,
        "report_code": r.report_code,
        "customer_name": r.customer_name,
        "application_name": r.application_name,
        "application_url": r.application_url,
        "assessment_category": r.assessment_category,
        "testing_methodology": r.testing_methodology,
        "assessment_start_date": r.assessment_start_date,
        "assessment_end_date": r.assessment_end_date,
        "report_date": r.report_date,
        "report_version": r.report_version,
        "prepared_by": r.prepared_by,
        "reviewed_by": r.reviewed_by,
        "template_key": r.template_key,
        "template_version": r.template_version,
        "status": r.status,
        "findings": loads_json(r.findings_json, []),
        "owasp_summary": loads_json(r.owasp_summary_json, []),
        "severity_stats": loads_json(r.severity_stats_json, {}),
        "qa_result": loads_json(r.qa_result_json, {}),
        "docx_filename": r.docx_filename,
        "has_pdf": bool(r.pdf_path and Path(r.pdf_path).exists()),
        "created_at": r.created_at.isoformat() if r.created_at else "",
    }


@router.post("/generate")
def generate_report(
    payload: GenerateReportRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    meta = payload.metadata
    if not payload.approved:
        raise HTTPException(status_code=400, detail="Please confirm findings review approval before generating the report.")

    # Resolve & verify template availability
    try:
        tkey = resolve_template_key(meta.assessment_category, meta.testing_methodology)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == tkey).first()
    if not tmpl or not tmpl.is_available or not Path(tmpl.file_path).exists():
        raise HTTPException(
            status_code=400,
            detail=f"Cannot generate report: required template ({tkey}) is missing.",
        )

    # Ensure findings have synchronized sorting, serial numbers, captions, and OWASP status
    findings = sort_findings_by_severity(list(payload.findings))
    if any(f.severity is None for f in findings):
        raise HTTPException(
            status_code=400,
            detail="One or more findings have missing severity. Please assign severity to all findings before generating.",
        )
    findings = assign_figure_captions(findings)
    stats = compute_severity_stats(findings)
    owasp_summary = build_owasp_assessment_summary(
        findings=findings,
        assessment_category=meta.assessment_category,
        edition=meta.owasp_edition,
        existing_summary=payload.owasp_summary,
    )

    date_part = (meta.report_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")).replace(".", "-").replace("/", "-")
    cat_part = (
        "WebApplication"
        if meta.assessment_category.startswith("Web")
        else "MobileApplication"
        if meta.assessment_category.startswith("Mobile")
        else "API"
    )
    meth_part = meta.testing_methodology.replace(" ", "")
    cust_part = sanitize_filename_part(meta.customer_name)
    app_part = sanitize_filename_part(meta.application_name)

    base_name = f"{cust_part}_{app_part}_{cat_part}_{meth_part}_CERTIN_Report_{date_part}"
    uid = uuid.uuid4().hex[:6]
    report_dir = GENERATED_DIR / f"{base_name}_{uid}"
    report_dir.mkdir(parents=True, exist_ok=True)

    docx_filename = f"{base_name}.docx"
    docx_path = report_dir / docx_filename
    pdf_path = report_dir / f"{base_name}.pdf"
    summary_xlsx_path = report_dir / f"{base_name}_Vulnerability_Summary.xlsx"
    owasp_xlsx_path = report_dir / f"{base_name}_OWASP_Summary.xlsx"
    report_code = f"CERTIN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uid.upper()}"

    generate_certin_docx_report(
        template_path=Path(tmpl.file_path),
        output_path=docx_path,
        meta=meta,
        findings=findings,
        owasp_summary=owasp_summary,
        report_code=report_code,
    )

    qa_result = run_report_qa(docx_path, meta, findings, owasp_summary)

    # Generate XLSX exports and attempt PDF conversion
    generate_vulnerability_summary_xlsx(summary_xlsx_path, meta, findings, stats)
    generate_owasp_summary_xlsx(owasp_xlsx_path, meta, owasp_summary)
    rendered_pdf = convert_docx_to_pdf(docx_path, pdf_path)

    rec = ReportRecord(
        report_code=report_code,
        customer_name=meta.customer_name,
        application_name=meta.application_name,
        application_url=meta.application_url,
        assessment_category=meta.assessment_category,
        testing_methodology=meta.testing_methodology,
        assessment_start_date=meta.assessment_start_date,
        assessment_end_date=meta.assessment_end_date,
        report_date=meta.report_date or date_part,
        report_version=meta.report_version,
        prepared_by=meta.prepared_by,
        reviewed_by=meta.reviewed_by,
        template_key=tkey,
        template_version=tmpl.version,
        status="generated" if qa_result.passed else "qa_warning",
        findings_json=dumps_json([f.model_dump() for f in findings]),
        owasp_summary_json=dumps_json([o.model_dump() for o in owasp_summary]),
        severity_stats_json=dumps_json(stats.model_dump()),
        qa_result_json=dumps_json(qa_result.model_dump()),
        docx_filename=docx_filename,
        docx_path=str(docx_path),
        pdf_path=str(rendered_pdf) if rendered_pdf else "",
        summary_xlsx_path=str(summary_xlsx_path),
        owasp_xlsx_path=str(owasp_xlsx_path),
        created_by=user.username,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    record_audit_log(
        db,
        user.username,
        "report.generate",
        "report",
        str(rec.id),
        f"Generated {docx_filename} (QA score: {qa_result.readiness_score}%)",
        request,
    )

    return {
        "id": rec.id,
        "report_code": report_code,
        "docx_filename": docx_filename,
        "has_pdf": rendered_pdf is not None,
        "severity_stats": stats.model_dump(),
        "qa_result": qa_result.model_dump(),
    }


@router.get("/{report_id}/download/{fmt}")
def download_report_artifact(
    report_id: int,
    fmt: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    r = db.query(ReportRecord).filter(ReportRecord.id == report_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found.")

    if fmt == "docx":
        p = Path(r.docx_path)
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        fname = r.docx_filename or p.name
    elif fmt == "pdf":
        if not r.pdf_path or not Path(r.pdf_path).exists():
            # Try rendering on demand
            pdf_target = Path(r.docx_path).with_suffix(".pdf")
            rendered = convert_docx_to_pdf(Path(r.docx_path), pdf_target)
            if not rendered:
                raise HTTPException(status_code=503, detail="PDF export unavailable: Microsoft Word or LibreOffice not accessible.")
            r.pdf_path = str(rendered)
            db.commit()
        p = Path(r.pdf_path)
        mime = "application/pdf"
        fname = p.name
    elif fmt == "summary_xlsx":
        p = Path(r.summary_xlsx_path)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        fname = p.name
    elif fmt == "owasp_xlsx":
        p = Path(r.owasp_xlsx_path)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        fname = p.name
    else:
        raise HTTPException(status_code=400, detail="Unsupported format. Choose docx, pdf, summary_xlsx, or owasp_xlsx.")

    if not p.exists():
        raise HTTPException(status_code=404, detail="Requested export file does not exist.")

    return FileResponse(path=str(p), filename=fname, media_type=mime)


@router.delete("/{report_id}")
def delete_report(
    report_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    r = db.query(ReportRecord).filter(ReportRecord.id == report_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Report not found.")
    if user.role != "admin" and r.created_by != user.username:
        raise HTTPException(status_code=403, detail="Only admin or report creator can delete this report.")
    db.delete(r)
    db.commit()
    record_audit_log(db, user.username, "report.delete", "report", str(report_id), r.docx_filename, request)
    return {"deleted": True, "id": report_id}
