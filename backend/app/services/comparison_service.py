"""Report comparison engine: compares two assessments without silently closing findings without evidence."""

import re
from typing import Any, Dict, List

from ..database import ReportRecord, loads_json


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def compare_two_reports(baseline: ReportRecord, current: ReportRecord) -> Dict[str, Any]:
    base_findings: List[dict] = loads_json(baseline.findings_json, [])
    curr_findings: List[dict] = loads_json(current.findings_json, [])

    base_map = {_norm_title(f.get("title", "")): f for f in base_findings}
    curr_map = {_norm_title(f.get("title", "")): f for f in curr_findings}

    newly_discovered = []
    remaining = []
    severity_changes = []
    absent_from_current = []

    for key, cf in curr_map.items():
        if key not in base_map:
            newly_discovered.append({
                "finding_id": cf.get("finding_id"),
                "title": cf.get("title"),
                "severity": cf.get("severity"),
            })
        else:
            bf = base_map[key]
            remaining.append({
                "finding_id": cf.get("finding_id"),
                "title": cf.get("title"),
                "baseline_severity": bf.get("severity"),
                "current_severity": cf.get("severity"),
            })
            if bf.get("severity") != cf.get("severity"):
                severity_changes.append({
                    "title": cf.get("title"),
                    "from_severity": bf.get("severity"),
                    "to_severity": cf.get("severity"),
                })

    for key, bf in base_map.items():
        if key not in curr_map:
            # Rule: Do not automatically mark a vulnerability closed without supporting reassessment evidence
            is_reassessment = "retest" in (current.assessment_category + " " + current.report_version).lower() or any(
                "retest" in (str(f.get("new_or_repeat", ""))).lower() for f in curr_findings
            )
            absent_from_current.append({
                "finding_id": bf.get("finding_id"),
                "title": bf.get("title"),
                "previous_severity": bf.get("severity"),
                "closure_status": "Verified Closed" if is_reassessment else "Not Observed in Current POC (Requires Reassessment Evidence)",
            })

    # OWASP status changes
    base_owasp = {o.get("code"): o for o in loads_json(baseline.owasp_summary_json, [])}
    curr_owasp = {o.get("code"): o for o in loads_json(current.owasp_summary_json, [])}
    owasp_changes = []
    for code, co in curr_owasp.items():
        bo = base_owasp.get(code)
        if bo and bo.get("status") != co.get("status"):
            owasp_changes.append({
                "code": code,
                "name": co.get("name"),
                "from_status": bo.get("status"),
                "to_status": co.get("status"),
            })

    return {
        "baseline_report": {
            "id": baseline.id,
            "report_code": baseline.report_code,
            "customer_name": baseline.customer_name,
            "application_name": baseline.application_name,
            "report_date": baseline.report_date,
        },
        "current_report": {
            "id": current.id,
            "report_code": current.report_code,
            "customer_name": current.customer_name,
            "application_name": current.application_name,
            "report_date": current.report_date,
        },
        "summary": {
            "newly_discovered": len(newly_discovered),
            "remaining": len(remaining),
            "absent_or_closed": len(absent_from_current),
            "severity_changes": len(severity_changes),
            "owasp_changes": len(owasp_changes),
        },
        "newly_discovered": newly_discovered,
        "remaining": remaining,
        "closed_or_absent": absent_from_current,
        "severity_changes": severity_changes,
        "owasp_changes": owasp_changes,
    }
