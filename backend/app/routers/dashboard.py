"""Dashboard analytics and overview metrics routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import AuditLog, ReportRecord, ReportTemplate, User, get_db, loads_json
from ..security import get_current_user


router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
def get_dashboard_stats(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    reports = db.query(ReportRecord).order_by(ReportRecord.created_at.desc()).all()
    templates = db.query(ReportTemplate).all()

    total_reports = len(reports)
    total_vulns = 0
    sev_totals = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0, "Informational": 0}
    by_category = {"Web": 0, "Mobile": 0, "API": 0}
    by_methodology = {"Black Box": 0, "Grey Box": 0, "iOS": 0, "Android": 0}

    recent_reports = []
    for idx, r in enumerate(reports):
        stats = loads_json(r.severity_stats_json, {})
        total_vulns += int(stats.get("total", 0))
        for s in sev_totals:
            sev_totals[s] += int(stats.get(s, 0))

        if r.assessment_category.startswith("Web"):
            by_category["Web"] += 1
        elif r.assessment_category.startswith("Mobile"):
            by_category["Mobile"] += 1
        elif r.assessment_category.startswith("API"):
            by_category["API"] += 1

        if r.testing_methodology in by_methodology:
            by_methodology[r.testing_methodology] += 1

        if idx < 8:
            recent_reports.append({
                "id": r.id,
                "report_code": r.report_code,
                "customer_name": r.customer_name,
                "application_name": r.application_name,
                "assessment_category": r.assessment_category,
                "testing_methodology": r.testing_methodology,
                "report_date": r.report_date,
                "status": r.status,
                "severity_stats": stats,
                "docx_filename": r.docx_filename,
            })

    available_templates = sum(1 for t in templates if t.is_available)
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()

    return {
        "total_reports": total_reports,
        "total_vulnerabilities": total_vulns,
        "critical_findings": sev_totals["Critical"],
        "high_findings": sev_totals["High"],
        "medium_findings": sev_totals["Medium"],
        "low_findings": sev_totals["Low"],
        "informational_findings": sev_totals["Informational"],
        "web_reports": by_category["Web"],
        "mobile_reports": by_category["Mobile"],
        "api_reports": by_category["API"],
        "blackbox_reports": by_methodology["Black Box"],
        "greybox_reports": by_methodology["Grey Box"],
        "ios_reports": by_methodology["iOS"],
        "android_reports": by_methodology["Android"],
        "templates_available": available_templates,
        "templates_total": len(templates),
        "recent_reports": recent_reports,
        "recent_activity": [
            {
                "id": l.id,
                "username": l.username,
                "action": l.action,
                "details": l.details,
                "created_at": l.created_at.isoformat() if l.created_at else "",
            }
            for l in logs
        ],
    }
