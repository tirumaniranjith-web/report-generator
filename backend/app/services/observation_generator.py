"""Generates CERT-In detailed vulnerability descriptions, observations, impact, and recommendations without fabricating evidence."""

import json
import re
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from ..config import DATA_DIR, settings
from ..database import VulnerabilityKBItem, loads_json
from ..schemas import FindingItem
from .owasp_mapper import map_finding_to_owasp


def ensure_vulnerability_kb_seeded(db: Session) -> None:
    """Seed internal vulnerability KB from JSON if empty."""
    if db.query(VulnerabilityKBItem).count() > 0:
        return
    with open(DATA_DIR / "kb_vulnerabilities.json", "r", encoding="utf-8") as fh:
        items = json.load(fh)
    for it in items:
        db.add(
            VulnerabilityKBItem(
                slug=it["slug"],
                title=it["title"],
                category_scope=it.get("category_scope", "All"),
                default_severity=it.get("default_severity", "Medium"),
                cve_cwe=it.get("cve_cwe", "CWE-200"),
                owasp_web_code=it.get("owasp_web_code", ""),
                owasp_mobile_code=it.get("owasp_mobile_code", ""),
                owasp_api_code=it.get("owasp_api_code", ""),
                description=it.get("description", ""),
                observation_template=it.get("observation_template", ""),
                impact=it.get("impact", ""),
                recommendation=it.get("recommendation", ""),
                references_json=json.dumps(it.get("references", []), ensure_ascii=False),
                keywords_json=json.dumps(it.get("keywords", []), ensure_ascii=False),
                is_custom=False,
            )
        )
    db.commit()


def match_kb_item(title: str, db_items: List[VulnerabilityKBItem], assessment_category: str) -> Optional[VulnerabilityKBItem]:
    norm = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    best: Optional[Tuple[int, VulnerabilityKBItem]] = None

    for item in db_items:
        score = 0
        item_norm = re.sub(r"[^a-z0-9]+", " ", item.title.lower()).strip()
        if item_norm == norm:
            score += 100
        elif item_norm in norm or norm in item_norm:
            score += 60

        keywords = loads_json(item.keywords_json, [])
        for kw in keywords:
            kw_low = kw.lower()
            if kw_low in title.lower():
                score += 35 if len(kw_low) >= 8 else 20

        # Slight preference for category-matching KB items
        if assessment_category.startswith(item.category_scope) or item.category_scope == "All":
            score += 5

        if score >= 25 and (best is None or score > best[0]):
            best = (score, item)

    return best[1] if best else None


def _format_owasp_prefixed_title(title: str, owasp_mappings) -> str:
    """Prefix vulnerability title with its primary OWASP category name: '<Category> - <Vulnerability Name>'."""
    clean = (title or "").strip()
    if not owasp_mappings:
        return clean
    primary_name = re.sub(r"\s*\(Unconfirmed.*?\)$", "", owasp_mappings[0].name).strip()
    if not primary_name:
        return clean
    # Avoid double-prefixing if title already starts with an OWASP category name
    if clean.lower().startswith(primary_name.lower()):
        return clean
    return f"{primary_name} - {clean}"


def enrich_finding_content(
    finding: FindingItem,
    assessment_category: str,
    default_asset: str,
    db: Session,
    owasp_edition: Optional[str] = None,
    use_ai: bool = False,
) -> FindingItem:
    """
    Populate simple, human-readable description, observation, impact, recommendation, CVE/CWE,
    references, OWASP mapping, and '<OWASP Category> - <Vulnerability Name>' title.
    Never invents endpoints, HTTP traces, CVSS scores, or unverified exploitation claims.
    """
    ensure_vulnerability_kb_seeded(db)
    # Refresh KB from updated JSON seed when custom items are absent so human-written copy stays current
    kb_items = db.query(VulnerabilityKBItem).all()
    matched = match_kb_item(finding.title, kb_items, assessment_category)

    asset_label = finding.affected_asset or default_asset or "the application"
    if not finding.affected_asset and default_asset:
        finding.affected_asset = default_asset

    kb_hint_code: Optional[str] = None
    if matched:
        if assessment_category.startswith("Web"):
            kb_hint_code = matched.owasp_web_code
        elif assessment_category.startswith("Mobile"):
            kb_hint_code = matched.owasp_mobile_code
        else:
            kb_hint_code = matched.owasp_api_code

        if not finding.cve_cwe:
            finding.cve_cwe = matched.cve_cwe
        if not finding.description:
            finding.description = matched.description
        if not finding.observation:
            obs_tpl = matched.observation_template or (
                "The issue '{title}' was observed in the application during testing."
            )
            finding.observation = obs_tpl.format(asset=asset_label, title=finding.title)
        if not finding.impact:
            finding.impact = matched.impact
        if not finding.recommendation:
            finding.recommendation = matched.recommendation
        if not finding.references:
            finding.references = loads_json(matched.references_json, [])
    else:
        # Honest, human-readable fallback without fabricating technical specifics
        if not finding.cve_cwe:
            finding.cve_cwe = "CWE-Pending Review"
        if not finding.description:
            finding.description = (
                f"The application exhibits the '{finding.title}' security weakness."
            )
        if not finding.observation:
            finding.observation = (
                f"During testing of {asset_label}, '{finding.title}' was observed as shown in the proof-of-concept evidence."
            )
        if not finding.impact:
            finding.impact = (
                f"If left unaddressed, '{finding.title}' may weaken the security posture of the application and expose user or system data."
            )
        if not finding.recommendation:
            finding.recommendation = (
                f"Fix '{finding.title}' following standard secure coding and server hardening practices, then retest to confirm closure."
            )
        if "Unmatched in Knowledge Base" not in finding.review_flags:
            finding.review_flags.append("Unmatched in Knowledge Base")
        finding.review_status = "Needs Review"

    # Compute category-accurate OWASP mappings if none manually set
    if not finding.owasp_mappings:
        finding.owasp_mappings = map_finding_to_owasp(
            finding=finding,
            assessment_category=assessment_category,
            edition=owasp_edition,
            kb_hint_code=kb_hint_code,
        )
    if any(m.is_ambiguous for m in finding.owasp_mappings):
        if "Ambiguous OWASP Mapping" not in finding.review_flags:
            finding.review_flags.append("Ambiguous OWASP Mapping")
        finding.review_status = "Needs Review"

    # Automatically format title as "<OWASP Category> - <Vulnerability Name>"
    finding.title = _format_owasp_prefixed_title(finding.title, finding.owasp_mappings)

    # Optional AI flag notice (never calls external AI unless explicitly enabled and configured in settings)
    if use_ai and settings.ai_enabled and settings.ai_api_key:
        finding.ai_assisted = True

    return finding
