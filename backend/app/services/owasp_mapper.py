"""Category-aware OWASP mapping and evidence-based Safe/Unsafe/Not Tested status engine."""

import json
import re
from typing import Dict, List, Optional

from ..config import DATA_DIR, settings
from ..schemas import (
    FindingItem,
    OwaspCategorySummary,
    OwaspMappingItem,
)


def load_owasp_catalogs() -> Dict:
    with open(DATA_DIR / "owasp_catalogs.json", "r", encoding="utf-8") as fh:
        return json.load(fh)


def get_edition_data(assessment_category: str, edition: Optional[str] = None) -> tuple[str, dict]:
    catalogs = load_owasp_catalogs()
    cat_block = catalogs.get(assessment_category)
    if not cat_block:
        raise ValueError(f"Unsupported assessment category for OWASP mapping: {assessment_category}")

    editions = cat_block["editions"]
    if edition and edition in editions:
        return edition, editions[edition]

    default_map = {
        "Web Application Security Testing": settings.default_owasp_web_edition,
        "Mobile Application Security Testing": settings.default_owasp_mobile_edition,
        "API Security Testing": settings.default_owasp_api_edition,
    }
    chosen = default_map.get(assessment_category)
    if chosen not in editions:
        chosen = next(iter(editions.keys()))
    return chosen, editions[chosen]


def map_finding_to_owasp(
    finding: FindingItem,
    assessment_category: str,
    edition: Optional[str] = None,
    kb_hint_code: Optional[str] = None,
) -> List[OwaspMappingItem]:
    """
    Map a finding strictly within the selected assessment category's OWASP catalog.
    Never mixes Web, Mobile, and API categories.
    """
    chosen_edition, ed_data = get_edition_data(assessment_category, edition)
    standard = ed_data["standard"]
    categories = ed_data["categories"]

    text_blob = f"{finding.title} {finding.description} {finding.observation} {finding.cve_cwe}".lower()
    scored: List[tuple[float, dict, str]] = []

    for cat in categories:
        score = 0.0
        matched_kws: List[str] = []

        # Direct KB hint match (handles edition translation if code prefix matches)
        if kb_hint_code:
            hint_prefix = kb_hint_code.split(":")[0].strip().lower()
            cat_prefix = cat["code"].split(":")[0].strip().lower()
            if kb_hint_code.lower() == cat["code"].lower():
                score += 0.65
                matched_kws.append(f"KB exact ({kb_hint_code})")
            elif hint_prefix == cat_prefix and chosen_edition == "2025":
                score += 0.55
                matched_kws.append(f"KB code ({kb_hint_code})")

        for kw in cat.get("keywords", []):
            kw_low = kw.lower()
            if re.search(r"\b" + re.escape(kw_low) + r"\b", text_blob) or kw_low in text_blob:
                # Longer phrases get higher specificity weight
                weight = 0.45 if len(kw_low) >= 10 else 0.30
                score += weight
                matched_kws.append(kw)

        if score > 0:
            confidence = min(0.98, round(score, 2))
            rationale = f"Matched: {', '.join(matched_kws[:4])}"
            scored.append((confidence, cat, rationale))

    scored.sort(key=lambda x: x[0], reverse=True)

    if not scored:
        # Flag ambiguous / unmapped so analyst reviews manually rather than guessing silently
        fallback_cat = categories[1] if len(categories) > 1 else categories[0]
        return [
            OwaspMappingItem(
                code=fallback_cat["code"],
                name=f"{fallback_cat['name']} (Unconfirmed – Manual Review)",
                standard=standard,
                edition=chosen_edition,
                confidence=0.25,
                is_ambiguous=True,
                rationale="Insufficient keyword match; requires manual OWASP review.",
            )
        ]

    top_conf = scored[0][0]
    is_ambiguous = top_conf < 0.55 or (len(scored) > 1 and (top_conf - scored[1][0]) < 0.12)

    mappings: List[OwaspMappingItem] = []
    for conf, cat, rationale in scored[:2]:
        if conf >= 0.40 or len(mappings) == 0:
            mappings.append(
                OwaspMappingItem(
                    code=cat["code"],
                    name=cat["name"],
                    standard=standard,
                    edition=chosen_edition,
                    confidence=conf,
                    is_ambiguous=is_ambiguous,
                    rationale=rationale,
                )
            )
    return mappings


def build_owasp_assessment_summary(
    findings: List[FindingItem],
    assessment_category: str,
    edition: Optional[str] = None,
    existing_summary: Optional[List[OwaspCategorySummary]] = None,
) -> List[OwaspCategorySummary]:
    """
    Generate evidence-based OWASP Application Status summary.
    CRITICAL RULE: Never mark a category 'Safe / No Vulnerability Identified' solely because it is absent
    from the POC document. Absent categories default to 'Not Tested' unless manually marked Safe with justification.
    """
    chosen_edition, ed_data = get_edition_data(assessment_category, edition)
    standard = ed_data["standard"]
    categories = ed_data["categories"]

    existing_by_code = {item.code: item for item in (existing_summary or [])}
    mapped_by_code: Dict[str, List[str]] = {c["code"]: [] for c in categories}
    code_by_name = {c["name"].strip().lower(): c["code"] for c in categories}

    for f in findings:
        matched_for_finding: set[str] = set()
        for m in f.owasp_mappings:
            clean_m_name = re.sub(r"\s*\(Unconfirmed.*?\)$", "", m.name or "").strip().lower()
            if m.code in mapped_by_code and not (m.name or "").endswith("(Unconfirmed – Manual Review)"):
                matched_for_finding.add(m.code)
            elif clean_m_name in code_by_name and not (m.name or "").endswith("(Unconfirmed – Manual Review)"):
                matched_for_finding.add(code_by_name[clean_m_name])
        # Also match if the finding title has an explicit "<OWASP Category> - <Title>" prefix
        if " - " in (f.title or ""):
            prefix = f.title.split(" - ", 1)[0].strip().lower()
            if prefix in code_by_name:
                matched_for_finding.add(code_by_name[prefix])
        for code in matched_for_finding:
            if f.finding_id not in mapped_by_code[code]:
                mapped_by_code[code].append(f.finding_id)

    result: List[OwaspCategorySummary] = []
    for cat in categories:
        code = cat["code"]
        linked_ids = mapped_by_code.get(code, [])
        prev = existing_by_code.get(code)

        if linked_ids:
            status = "Unsafe / Vulnerable"
            justification = f"Supported by POC finding(s): {', '.join(linked_ids)}."
        elif prev and prev.status in (
            "Safe / No Vulnerability Identified",
            "Inconclusive",
            "Not Applicable",
        ):
            # Preserve explicit reviewer/analyst manual overrides
            status = prev.status
            justification = prev.justification or "Manually verified by assessor."
        else:
            status = "Not Tested"
            justification = "No supporting test evidence in supplied POC document."

        result.append(
            OwaspCategorySummary(
                number=cat["number"],
                code=code,
                name=cat["name"],
                standard=standard,
                edition=chosen_edition,
                status=status,  # type: ignore[arg-type]
                mapped_finding_ids=linked_ids,
                justification=justification,
            )
        )
    return result
