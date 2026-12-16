"""Six-template management, automatic selection, validation, versioning, and recovery."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional

from docx import Document
from sqlalchemy.orm import Session

from ..config import DATA_DIR, TEMPLATES_DIR, TEMPLATE_VERSIONS_DIR
from ..database import ReportTemplate, TemplateVersion
from ..security import validate_docx_bytes
from .template_sanitizer import sanitize_template_bytes


TEMPLATE_SPECS: List[Dict[str, str]] = [
    {
        "template_key": "web_blackbox",
        "display_name": "Web Application – Black Box VAPT Template",
        "filename": "Web_BlackBox_Template.docx",
        "assessment_category": "Web Application Security Testing",
        "testing_methodology": "Black Box",
    },
    {
        "template_key": "web_greybox",
        "display_name": "Web Application – Grey Box VAPT Template",
        "filename": "Web_GreyBox_Template.docx",
        "assessment_category": "Web Application Security Testing",
        "testing_methodology": "Grey Box",
    },
    {
        "template_key": "mobile_ios",
        "display_name": "Mobile Application – iOS VAPT Template",
        "filename": "Mobile_iOS_Template.docx",
        "assessment_category": "Mobile Application Security Testing",
        "testing_methodology": "iOS",
    },
    {
        "template_key": "mobile_android",
        "display_name": "Mobile Application – Android VAPT Template",
        "filename": "Mobile_Android_Template.docx",
        "assessment_category": "Mobile Application Security Testing",
        "testing_methodology": "Android",
    },
    {
        "template_key": "api_blackbox",
        "display_name": "API Security – Black Box VAPT Template",
        "filename": "API_BlackBox_Template.docx",
        "assessment_category": "API Security Testing",
        "testing_methodology": "Black Box",
    },
    {
        "template_key": "api_greybox",
        "display_name": "API Security – Grey Box VAPT Template",
        "filename": "API_GreyBox_Template.docx",
        "assessment_category": "API Security Testing",
        "testing_methodology": "Grey Box",
    },
]

TEMPLATES_MASTER_DIR = DATA_DIR / "templates_master"

# Source master templates uploaded by user (kept untouched outside runtime storage)
UPLOADED_WEB_TEMPLATE_CANDIDATES = [
    TEMPLATES_MASTER_DIR / "web_blackbox.docx",
    Path(r"C:\Users\Admin\.gemini\antigravity\brain\c827d253-4ca2-46e0-a82a-19d89a7ca65e\.user_uploaded\media_1797397685503_dda13b91.docx"),
    DATA_DIR / "master_certin_template.docx",
]


def resolve_template_key(assessment_category: str, testing_methodology: str) -> str:
    for spec in TEMPLATE_SPECS:
        if (
            spec["assessment_category"] == assessment_category
            and spec["testing_methodology"] == testing_methodology
        ):
            return spec["template_key"]
    raise ValueError(f"Unsupported assessment combination: {assessment_category} / {testing_methodology}")


def _load_owasp_rows_for_category(category: str) -> tuple[str, list[tuple[str, str, str]]]:
    catalog_path = DATA_DIR / "owasp_catalogs.json"
    with open(catalog_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    cat_block = data.get(category, {})
    editions = cat_block.get("editions", {})
    first_edition = next(iter(editions.values()), {})
    table_title = first_edition.get("table_title", "OWASP Top 10 Vulnerabilities")
    rows = []
    for item in first_edition.get("categories", []):
        rows.append((str(item["number"]), item["name"], "Safe"))
    return table_title, rows


def _find_master_template_bytes(template_key: str) -> bytes:
    dedicated = TEMPLATES_MASTER_DIR / f"{template_key}.docx"
    if dedicated.exists():
        return dedicated.read_bytes()
    for cand in UPLOADED_WEB_TEMPLATE_CANDIDATES:
        if cand.exists():
            return cand.read_bytes()
    raise FileNotFoundError(f"Master VAPT DOCX template not found for seeding '{template_key}'.")


def ensure_six_templates_seeded(db: Session) -> None:
    """Seed the six independent template slots from dedicated masters, keeping user custom uploads intact."""
    local_master = DATA_DIR / "master_certin_template.docx"
    if not local_master.exists():
        for cand in UPLOADED_WEB_TEMPLATE_CANDIDATES:
            if cand.exists() and cand != local_master:
                shutil.copy2(cand, local_master)
                break

    # Remove deprecated mobile_blackbox / mobile_greybox slots if migrating an existing DB
    valid_keys = {s["template_key"] for s in TEMPLATE_SPECS}
    stale_rows = db.query(ReportTemplate).filter(~ReportTemplate.template_key.in_(valid_keys)).all()
    if stale_rows:
        for stale in stale_rows:
            db.query(TemplateVersion).filter(TemplateVersion.template_id == stale.id).delete()
            stale_path = Path(stale.file_path)
            if stale_path.exists():
                stale_path.unlink(missing_ok=True)
            db.delete(stale)
        db.commit()

    for spec in TEMPLATE_SPECS:
        key = spec["template_key"]
        target_path = TEMPLATES_DIR / spec["filename"]
        existing = db.query(ReportTemplate).filter(ReportTemplate.template_key == key).first()

        # Skip overwriting if user manually uploaded a custom replacement for this slot
        if existing and existing.is_custom and Path(existing.file_path).exists():
            continue

        raw_master = _find_master_template_bytes(key)
        has_dedicated_master = (TEMPLATES_MASTER_DIR / f"{key}.docx").exists()

        # Seed / sanitize directly from each slot's dedicated real reference template
        cleaned_bytes = sanitize_template_bytes(
            raw_master,
            target_category=spec["assessment_category"],
            target_methodology=spec["testing_methodology"],
        )
        file_hash = hashlib.sha256(cleaned_bytes).hexdigest()

        if existing and Path(existing.file_path).exists() and existing.file_hash == file_hash:
            continue

        target_path.write_bytes(cleaned_bytes)

        if existing:
            existing.display_name = spec["display_name"]
            existing.filename = spec["filename"]
            existing.assessment_category = spec["assessment_category"]
            existing.testing_methodology = spec["testing_methodology"]
            existing.file_path = str(target_path)
            existing.file_hash = file_hash
            existing.is_available = True
            existing.updated_at = datetime.now(timezone.utc)
            db.commit()
        else:
            tmpl = ReportTemplate(
                template_key=key,
                display_name=spec["display_name"],
                filename=spec["filename"],
                assessment_category=spec["assessment_category"],
                testing_methodology=spec["testing_methodology"],
                version="1.0.0",
                file_path=str(target_path),
                file_hash=file_hash,
                is_available=True,
                is_custom=False,
            )
            db.add(tmpl)
            db.commit()
            db.refresh(tmpl)

            ver_path = TEMPLATE_VERSIONS_DIR / f"{key}_v1.0.0.docx"
            ver_path.write_bytes(cleaned_bytes)
            db.add(
                TemplateVersion(
                    template_id=tmpl.id,
                    version="1.0.0",
                    file_path=str(ver_path),
                    file_hash=file_hash,
                    uploaded_by="system",
                    notes="Sanitized reference VAPT template" if has_dedicated_master else "Clean VAPT starter template",
                )
            )
            db.commit()


def inspect_template_preview(file_path: Path) -> Dict[str, Any]:
    """Inspect a DOCX template's sections, tables, fonts, and layout metadata for preview."""
    doc = Document(str(file_path))
    headings = []
    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        style_name = p.style.name if p.style else "Normal"
        if style_name.startswith("Heading") or style_name == "Title" or txt in (
            "Introduction",
            "Engagement Scope",
            "Tools/ Software used.",
            "OWASP Top 10 Vulnerabilities vs Application State",
            "Graphical Representation",
            "Executive Summary",
            "Detailed Observations",
            "Overall Conclusion",
        ):
            headings.append({"style": style_name, "text": txt[:120]})

    tables_summary = []
    for idx, tbl in enumerate(doc.tables):
        row0 = [c.text.strip().replace("\n", " ")[:40] for c in tbl.rows[0].cells] if tbl.rows else []
        tables_summary.append({"index": idx, "rows": len(tbl.rows), "cols": len(tbl.columns), "header_preview": row0})

    header_logos = 0
    for sec in doc.sections:
        for hf in (sec.header, sec.first_page_header, sec.even_page_header):
            for p in hf.paragraphs:
                header_logos += len(p._element.xpath('.//*[local-name()="blip"] | .//*[local-name()="imagedata"]'))

    return {
        "paragraphs_count": len(doc.paragraphs),
        "tables_count": len(doc.tables),
        "sections_count": len(doc.sections),
        "header_logo_count": header_logos,
        "headings": headings[:25],
        "tables": tables_summary,
    }


def replace_template_file(
    db: Session,
    template_key: str,
    raw_bytes: bytes,
    original_filename: str,
    uploaded_by: str,
    strip_logos: bool = False,
    notes: str = "",
) -> ReportTemplate:
    """Validate and replace an individual template slot without touching the other 5 templates."""
    validate_docx_bytes(raw_bytes, original_filename)
    tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == template_key).first()
    if not tmpl:
        raise ValueError(f"Unknown template key: {template_key}")

    final_bytes = (
        sanitize_template_bytes(
            raw_bytes,
            target_category=tmpl.assessment_category,
            target_methodology=tmpl.testing_methodology,
        )
        if strip_logos
        else raw_bytes
    )

    # Validate it opens cleanly in python-docx
    target_path = TEMPLATES_DIR / tmpl.filename
    tmp_path = TEMPLATES_DIR / f".tmp_{tmpl.filename}"
    tmp_path.write_bytes(final_bytes)
    try:
        doc = Document(str(tmp_path))
        if len(doc.tables) < 3:
            raise ValueError("Template validation failed: expected structured VAPT tables inside the DOCX.")
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise

    # Bump version cleanly (e.g., 1.0.0 -> 1.0.1)
    parts = tmpl.version.split(".")
    try:
        new_version = f"{parts[0]}.{parts[1]}.{int(parts[2]) + 1}"
    except Exception:
        new_version = f"{tmpl.version}.1"

    shutil.move(str(tmp_path), str(target_path))
    file_hash = hashlib.sha256(final_bytes).hexdigest()

    ver_path = TEMPLATE_VERSIONS_DIR / f"{template_key}_v{new_version}.docx"
    ver_path.write_bytes(final_bytes)

    tmpl.version = new_version
    tmpl.file_path = str(target_path)
    tmpl.file_hash = file_hash
    tmpl.is_available = True
    tmpl.is_custom = True
    tmpl.updated_at = datetime.now(timezone.utc)
    db.add(
        TemplateVersion(
            template_id=tmpl.id,
            version=new_version,
            file_path=str(ver_path),
            file_hash=file_hash,
            uploaded_by=uploaded_by,
            notes=notes or f"Replaced from {original_filename}",
        )
    )
    db.commit()
    db.refresh(tmpl)
    return tmpl


def recover_template_version(db: Session, template_key: str, version_id: int, actor: str) -> ReportTemplate:
    """Restore an earlier archived version of a template."""
    tmpl = db.query(ReportTemplate).filter(ReportTemplate.template_key == template_key).first()
    if not tmpl:
        raise ValueError(f"Unknown template key: {template_key}")
    ver = (
        db.query(TemplateVersion)
        .filter(TemplateVersion.id == version_id, TemplateVersion.template_id == tmpl.id)
        .first()
    )
    if not ver or not Path(ver.file_path).exists():
        raise ValueError("Requested template version file not found.")

    raw_bytes = Path(ver.file_path).read_bytes()
    return replace_template_file(
        db=db,
        template_key=template_key,
        raw_bytes=raw_bytes,
        original_filename=tmpl.filename,
        uploaded_by=actor,
        strip_logos=False,
        notes=f"Restored from version {ver.version}",
    )
