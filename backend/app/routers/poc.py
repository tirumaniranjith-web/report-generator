"""POC DOCX upload, extraction, and dynamic recalculation routes."""

from pathlib import Path
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from ..config import UPLOADS_DIR
from ..database import ReportTemplate, User, get_db
from ..schemas import AnalyzePocResponse, RecalculateRequest
from ..security import cleanup_expired_uploads, get_current_user, record_audit_log, validate_docx_bytes
from ..services.caption_engine import assign_figure_captions
from ..services.observation_generator import enrich_finding_content
from ..services.owasp_mapper import build_owasp_assessment_summary, map_finding_to_owasp
from ..services.poc_extractor import extract_poc_documents
from ..services.severity_engine import compute_severity_stats, sort_findings_by_severity
from ..services.template_manager import resolve_template_key


router = APIRouter(prefix="/api/poc", tags=["poc"])


@router.post("/analyze", response_model=AnalyzePocResponse)
async def analyze_poc_documents(
    request: Request,
    files: List[UploadFile] = File(...),
    assessment_category: str = Form(...),
    testing_methodology: str = Form(...),
    application_url: str = Form(""),
    owasp_edition: Optional[str] = Form(None),
    use_ai_assistance: bool = Form(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    cleanup_expired_uploads()
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one POC DOCX file.")

    # Verify required template exists before proceeding
    tkey = resolve_template_key(assessment_category, testing_methodology)
    tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == tkey).first()
    if not tmpl or not tmpl.is_available or not Path(tmpl.file_path).exists():
        raise HTTPException(
            status_code=400,
            detail=f"Required CERT-In template ({tkey}) is missing. Upload it in Template Management first.",
        )

    validated_files: List[tuple[str, bytes]] = []
    temp_paths: List[Path] = []
    try:
        for uf in files:
            raw = await uf.read()
            fname = uf.filename or "poc.docx"
            validate_docx_bytes(raw, fname)
            # Store securely in temporary folder with random name, then delete right after parsing
            tmp_file = UPLOADS_DIR / f"{uuid.uuid4().hex}_{Path(fname).name}"
            tmp_file.write_bytes(raw)
            temp_paths.append(tmp_file)
            validated_files.append((fname, raw))

        extracted = extract_poc_documents(validated_files, default_url=application_url)
    finally:
        for tp in temp_paths:
            tp.unlink(missing_ok=True)

    findings = extracted["findings"]
    default_asset = application_url or extracted["extracted_metadata"].get("application_url", "")

    for f in findings:
        enrich_finding_content(
            finding=f,
            assessment_category=assessment_category,
            default_asset=default_asset,
            db=db,
            owasp_edition=owasp_edition,
            use_ai=use_ai_assistance,
        )

    findings = sort_findings_by_severity(findings)
    findings = assign_figure_captions(findings)
    stats = compute_severity_stats(findings)
    owasp_summary = build_owasp_assessment_summary(
        findings=findings,
        assessment_category=assessment_category,
        edition=owasp_edition,
    )

    record_audit_log(
        db,
        user.username,
        "poc.analyze",
        "poc",
        tkey,
        f"Analyzed {len(validated_files)} POC doc(s) -> {len(findings)} findings",
        request,
    )

    return AnalyzePocResponse(
        findings=findings,
        severity_stats=stats,
        owasp_summary=owasp_summary,
        extracted_metadata=extracted["extracted_metadata"],
        warnings=extracted["warnings"],
        template_status={
            "template_key": tmpl.template_key,
            "filename": tmpl.filename,
            "version": tmpl.version,
            "is_available": True,
        },
    )


@router.post("/recalculate")
def recalculate_findings(
    payload: RecalculateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Recalculate severity sorting, serial numbers, Figure X.Y captions, stats, and OWASP status live."""
    findings = list(payload.findings)
    for f in findings:
        if not f.owasp_mappings:
            f.owasp_mappings = map_finding_to_owasp(f, payload.assessment_category, payload.owasp_edition)

    findings = sort_findings_by_severity(findings, preserve_manual_order=payload.preserve_manual_order)
    findings = assign_figure_captions(findings)
    stats = compute_severity_stats(findings)
    owasp_summary = build_owasp_assessment_summary(
        findings=findings,
        assessment_category=payload.assessment_category,
        edition=payload.owasp_edition,
        existing_summary=payload.owasp_summary,
    )
    return {
        "findings": [f.model_dump() for f in findings],
        "severity_stats": stats.model_dump(),
        "owasp_summary": [o.model_dump() for o in owasp_summary],
    }
