"""Application settings & security audit log routes."""

from typing import Any, Dict
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..config import settings
from ..database import AppSetting, AuditLog, User, dumps_json, get_db, loads_json
from ..security import cleanup_expired_uploads, get_current_user, record_audit_log, require_roles


router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("")
def get_settings(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    row = db.query(AppSetting).filter(AppSetting.key == "platform_config").first()
    stored = loads_json(row.value_json, {}) if row else {}
    return {
        "ai_enabled": stored.get("ai_enabled", settings.ai_enabled),
        "ai_provider": stored.get("ai_provider", settings.ai_provider),
        "ai_model": stored.get("ai_model", settings.ai_model),
        "default_owasp_web_edition": stored.get("default_owasp_web_edition", settings.default_owasp_web_edition),
        "default_owasp_mobile_edition": stored.get("default_owasp_mobile_edition", settings.default_owasp_mobile_edition),
        "default_owasp_api_edition": stored.get("default_owasp_api_edition", settings.default_owasp_api_edition),
        "max_upload_mb": settings.max_upload_bytes // (1024 * 1024),
        "upload_retention_hours": stored.get("upload_retention_hours", settings.upload_retention_hours),
        "database_backend": "PostgreSQL" if settings.database_url.startswith("postgres") else "SQLite (PostgreSQL-ready)",
    }


@router.put("")
def update_settings(
    payload: Dict[str, Any],
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    allowed_keys = {
        "ai_enabled",
        "ai_provider",
        "ai_model",
        "default_owasp_web_edition",
        "default_owasp_mobile_edition",
        "default_owasp_api_edition",
        "upload_retention_hours",
    }
    clean = {k: v for k, v in payload.items() if k in allowed_keys}
    row = db.query(AppSetting).filter(AppSetting.key == "platform_config").first()
    if row:
        merged = {**loads_json(row.value_json, {}), **clean}
        row.value_json = dumps_json(merged)
    else:
        merged = clean
        db.add(AppSetting(key="platform_config", value_json=dumps_json(merged)))
    db.commit()

    if "default_owasp_web_edition" in merged:
        settings.default_owasp_web_edition = str(merged["default_owasp_web_edition"])
    if "ai_enabled" in merged:
        settings.ai_enabled = bool(merged["ai_enabled"])

    record_audit_log(db, admin.username, "settings.update", "settings", "platform_config", dumps_json(clean), request)
    return merged


@router.get("/audit-logs")
def get_audit_logs(limit: int = 50, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "reviewer"))):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 200)).all()
    return [
        {
            "id": l.id,
            "username": l.username,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": l.details,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat() if l.created_at else "",
        }
        for l in logs
    ]


@router.post("/cleanup-uploads")
def trigger_upload_cleanup(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    removed = cleanup_expired_uploads(max_age_hours=0)
    record_audit_log(db, admin.username, "security.cleanup_uploads", "storage", "uploads", f"Removed {removed} temp files", request)
    return {"removed_files": removed}
