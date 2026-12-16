"""Automatic Figure X.Y caption generator synchronized with Finding ID and serial number."""

from typing import List

from ..schemas import FindingItem


def assign_figure_captions(findings: List[FindingItem]) -> List[FindingItem]:
    """
    Generate captions in the convention:
      Fig <serial>.<seq>: <Vulnerability Name> [– <Evidence Context>]
    Recalculates cleanly whenever findings are sorted or reordered.
    """
    for f in findings:
        s_no = f.serial_number
        total_imgs = len(f.screenshots)
        for idx, shot in enumerate(f.screenshots, start=1):
            hint = (shot.context_hint or "").strip()
            if hint:
                shot.caption = f"Fig {s_no}.{idx}: {f.title} – {hint}"
            elif total_imgs > 1:
                shot.caption = f"Fig {s_no}.{idx}: {f.title} – Evidence {idx}"
            else:
                shot.caption = f"Fig {s_no}.{idx}: {f.title}"
    return findings
