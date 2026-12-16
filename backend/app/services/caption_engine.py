"""Automatic Figure X.Y caption generator synchronized with Finding ID and serial number."""

from typing import List

from ..schemas import FindingItem


def assign_figure_captions(findings: List[FindingItem]) -> List[FindingItem]:
    """
    Generate captions in the convention:
      Fig <serial>.<seq>: <Vulnerability Name> – <POC Figure Description>
    Leaves caption blank when no figure description was provided in the POC document.
    """
    for f in findings:
        s_no = f.serial_number
        for idx, shot in enumerate(f.screenshots, start=1):
            hint = (shot.context_hint or "").strip()
            if hint:
                shot.caption = f"Fig {s_no}.{idx}: {f.title} – {hint}"
            else:
                shot.caption = ""
    return findings
