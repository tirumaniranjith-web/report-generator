"""Vulnerability Knowledge Base library management routes."""

import json
import re
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import User, VulnerabilityKBItem, get_db, loads_json
from ..schemas import VulnerabilityKBInput
from ..security import get_current_user, record_audit_log
from ..services.observation_generator import ensure_vulnerability_kb_seeded


router = APIRouter(prefix="/api/library", tags=["library"])


def _serialize_kb(it: VulnerabilityKBItem) -> dict:
    return {
        "id": it.id,
        "slug": it.slug,
        "title": it.title,
        "category_scope": it.category_scope,
        "default_severity": it.default_severity,
        "cve_cwe": it.cve_cwe,
        "owasp_web_code": it.owasp_web_code,
        "owasp_mobile_code": it.owasp_mobile_code,
        "owasp_api_code": it.owasp_api_code,
        "description": it.description,
        "observation_template": it.observation_template,
        "impact": it.impact,
        "recommendation": it.recommendation,
        "references": loads_json(it.references_json, []),
        "keywords": loads_json(it.keywords_json, []),
        "is_custom": it.is_custom,
    }


@router.get("")
def list_kb_items(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    ensure_vulnerability_kb_seeded(db)
    items = db.query(VulnerabilityKBItem).order_by(VulnerabilityKBItem.title.asc()).all()
    return [_serialize_kb(it) for it in items]


@router.post("")
def create_kb_item(
    payload: VulnerabilityKBInput,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ensure_vulnerability_kb_seeded(db)
    slug = re.sub(r"[^a-z0-9]+", "-", payload.title.lower()).strip("-")
    if db.query(VulnerabilityKBItem).filter(VulnerabilityKBItem.slug == slug).first():
        raise HTTPException(status_code=400, detail="A knowledge base entry with a similar title already exists.")

    item = VulnerabilityKBItem(
        slug=slug,
        title=payload.title.strip(),
        category_scope=payload.category_scope,
        default_severity=payload.default_severity,
        cve_cwe=payload.cve_cwe,
        owasp_web_code=payload.owasp_web_code,
        owasp_mobile_code=payload.owasp_mobile_code,
        owasp_api_code=payload.owasp_api_code,
        description=payload.description,
        observation_template=payload.observation_template,
        impact=payload.impact,
        recommendation=payload.recommendation,
        references_json=json.dumps(payload.references, ensure_ascii=False),
        keywords_json=json.dumps(payload.keywords, ensure_ascii=False),
        is_custom=True,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    record_audit_log(db, user.username, "library.create", "vuln_kb", str(item.id), item.title, request)
    return _serialize_kb(item)


@router.put("/{item_id}")
def update_kb_item(
    item_id: int,
    payload: VulnerabilityKBInput,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = db.query(VulnerabilityKBItem).filter(VulnerabilityKBItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Vulnerability KB entry not found.")
    item.title = payload.title.strip()
    item.category_scope = payload.category_scope
    item.default_severity = payload.default_severity
    item.cve_cwe = payload.cve_cwe
    item.owasp_web_code = payload.owasp_web_code
    item.owasp_mobile_code = payload.owasp_mobile_code
    item.owasp_api_code = payload.owasp_api_code
    item.description = payload.description
    item.observation_template = payload.observation_template
    item.impact = payload.impact
    item.recommendation = payload.recommendation
    item.references_json = json.dumps(payload.references, ensure_ascii=False)
    item.keywords_json = json.dumps(payload.keywords, ensure_ascii=False)
    db.commit()
    db.refresh(item)
    record_audit_log(db, user.username, "library.update", "vuln_kb", str(item.id), item.title, request)
    return _serialize_kb(item)


@router.delete("/{item_id}")
def delete_kb_item(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    item = db.query(VulnerabilityKBItem).filter(VulnerabilityKBItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Vulnerability KB entry not found.")
    db.delete(item)
    db.commit()
    record_audit_log(db, user.username, "library.delete", "vuln_kb", str(item_id), item.title, request)
    return {"deleted": True, "id": item_id}
