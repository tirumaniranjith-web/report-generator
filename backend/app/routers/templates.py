"""Template Management & automatic template selection routes."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..database import ReportTemplate, TemplateVersion, User, get_db
from ..security import get_current_user, record_audit_log, require_roles
from ..services.template_manager import (
    inspect_template_preview,
    recover_template_version,
    replace_template_file,
    resolve_template_key,
)


router = APIRouter(prefix="/api/templates", tags=["templates"])


def _serialize_template(t: ReportTemplate) -> dict:
    exists = Path(t.file_path).exists() if t.file_path else False
    return {
        "id": t.id,
        "template_key": t.template_key,
        "display_name": t.display_name,
        "filename": t.filename,
        "assessment_category": t.assessment_category,
        "testing_methodology": t.testing_methodology,
        "version": t.version,
        "file_hash": t.file_hash[:16],
        "is_available": bool(t.is_available and exists),
        "is_custom": t.is_custom,
        "uploaded_at": t.uploaded_at.isoformat() if t.uploaded_at else "",
        "updated_at": t.updated_at.isoformat() if t.updated_at else "",
    }


@router.get("")
def list_templates(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    templates = db.query(ReportTemplate).order_by(ReportTemplate.id.asc()).all()
    return [_serialize_template(t) for t in templates]


@router.get("/resolve")
def resolve_template(
    assessment_category: str,
    testing_methodology: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    try:
        tkey = resolve_template_key(assessment_category, testing_methodology)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == tkey).first()
    if not tmpl or not tmpl.is_available or not Path(tmpl.file_path).exists():
        return {
            "template_key": tkey,
            "is_available": False,
            "error": f"Required CERT-In template ({tkey}) is missing. Report generation is blocked until uploaded.",
        }
    data = _serialize_template(tmpl)
    data["preview"] = inspect_template_preview(Path(tmpl.file_path))
    return data


@router.get("/{template_key}/preview")
def preview_template(
    template_key: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == template_key).first()
    if not tmpl or not Path(tmpl.file_path).exists():
        raise HTTPException(status_code=404, detail="Template not found or missing on disk.")
    versions = (
        db.query(TemplateVersion)
        .filter(TemplateVersion.template_id == tmpl.id)
        .order_by(TemplateVersion.created_at.desc())
        .all()
    )
    return {
        **_serialize_template(tmpl),
        "preview": inspect_template_preview(Path(tmpl.file_path)),
        "versions": [
            {
                "id": v.id,
                "version": v.version,
                "uploaded_by": v.uploaded_by,
                "notes": v.notes,
                "created_at": v.created_at.isoformat() if v.created_at else "",
            }
            for v in versions
        ],
    }


@router.get("/{template_key}/download")
def download_template(
    template_key: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == template_key).first()
    if not tmpl or not Path(tmpl.file_path).exists():
        raise HTTPException(status_code=404, detail="Template file not found.")
    return FileResponse(
        path=tmpl.file_path,
        filename=tmpl.filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.post("/{template_key}/replace")
async def replace_template(
    template_key: str,
    request: Request,
    file: UploadFile = File(...),
    strip_logos: bool = Form(False),
    notes: str = Form(""),
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    raw_bytes = await file.read()
    try:
        updated = replace_template_file(
            db=db,
            template_key=template_key,
            raw_bytes=raw_bytes,
            original_filename=file.filename or "template.docx",
            uploaded_by=admin.username,
            strip_logos=strip_logos,
            notes=notes,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Template validation failed: {exc}")

    record_audit_log(
        db,
        admin.username,
        "template.replace",
        "template",
        template_key,
        f"Updated to v{updated.version} from {file.filename}",
        request,
    )
    return _serialize_template(updated)


@router.post("/{template_key}/recover/{version_id}")
def recover_version(
    template_key: str,
    version_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    try:
        updated = recover_template_version(db, template_key, version_id, admin.username)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    record_audit_log(
        db,
        admin.username,
        "template.recover",
        "template",
        template_key,
        f"Recovered version ID {version_id} -> v{updated.version}",
        request,
    )
    return _serialize_template(updated)
