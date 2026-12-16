"""Automatic severity-wise sorting, serial renumbering, and live statistics calculation."""

from typing import List

from ..schemas import FindingItem, SeverityStats


SEVERITY_ORDER = {
    "Critical": 0,
    "High": 1,
    "Medium": 2,
    "Low": 3,
    "Informational": 4,
}


def sort_findings_by_severity(findings: List[FindingItem], preserve_manual_order: bool = False) -> List[FindingItem]:
    """
    Sort findings Critical -> High -> Medium -> Low -> Informational.
    Within the same severity level, preserve original_order.
    Unclassified (None) severities are placed at the end for manual review.
    """
    if preserve_manual_order:
        ordered = list(findings)
    else:
        ordered = sorted(
            findings,
            key=lambda f: (
                SEVERITY_ORDER.get(f.severity, 99) if f.severity else 99,
                f.original_order,
            ),
        )

    for idx, f in enumerate(ordered, start=1):
        f.serial_number = idx
        f.bookmark_name = f"vapt_obs_{idx}"
    return ordered


def compute_severity_stats(findings: List[FindingItem]) -> SeverityStats:
    counts = {
        "Critical": 0,
        "High": 0,
        "Medium": 0,
        "Low": 0,
        "Informational": 0,
    }
    for f in findings:
        if f.severity in counts:
            counts[f.severity] += 1

    total = len(findings)
    percentages = {
        k: round((v / total) * 100.0, 1) if total > 0 else 0.0
        for k, v in counts.items()
    }

    if counts["Critical"] > 0:
        overall_risk = "Critical"
    elif counts["High"] > 0:
        overall_risk = "High"
    elif counts["Medium"] > 0:
        overall_risk = "Medium"
    elif counts["Low"] > 0:
        overall_risk = "Low"
    else:
        overall_risk = "Informational"

    return SeverityStats(
        Critical=counts["Critical"],
        High=counts["High"],
        Medium=counts["Medium"],
        Low=counts["Low"],
        Informational=counts["Informational"],
        total=total,
        percentages=percentages,
        overall_risk=overall_risk,
    )
