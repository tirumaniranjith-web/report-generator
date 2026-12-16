"""Intelligent POC DOCX extraction engine: extracts vulnerability names, severities, metadata, and lossless screenshots."""

import base64
import hashlib
import io
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from docx import Document
from PIL import Image

from ..schemas import FindingItem, ScreenshotEvidence, SeverityLevel


SEVERITY_PATTERNS = [
    (re.compile(r"\bcritical\b", re.IGNORECASE), "Critical"),
    (re.compile(r"\bhigh\b", re.IGNORECASE), "High"),
    (re.compile(r"\bmedium\b|\bmoderate\b", re.IGNORECASE), "Medium"),
    (re.compile(r"\blow\b", re.IGNORECASE), "Low"),
    (re.compile(r"\binfo(?:rmational)?\b", re.IGNORECASE), "Informational"),
]

SEVERITY_LINE_RE = re.compile(
    r"^\s*(?:severity|risk(?:\s*rating)?|criticality)\s*[:\-–—]\s*(.+?)\s*$",
    re.IGNORECASE,
)
VULN_LABEL_RE = re.compile(
    r"^\s*(?:vulnerability(?:\s*name|\s*title)?|finding(?:\s*name|\s*title)?|title|observation|issue)\s*[:\-–—]\s*(.+?)\s*$",
    re.IGNORECASE,
)
ASSET_LINE_RE = re.compile(
    r"^\s*(?:url|endpoint|affected\s*(?:url|asset|endpoint)|target)\s*[:\-–—]\s*(.+?)\s*$",
    re.IGNORECASE,
)
URL_ONLY_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
SEPARATOR_RE = re.compile(r"^[\-\_=*•\s]{3,}$")
EVIDENCE_CONTEXT_RE = re.compile(
    r"^\s*(?:request(?:\s*&\s*response)?\s*evidence|response\s*evidence|poc(?:\s*(?:evidence|screenshot))?(?:\s*\d+)?|"
    r"evidence(?:\s*\d+)?|screenshot(?:\s*\d+)?|fig(?:ure)?\s*\d+(?:\.\d+)?(?:\s*[:\-–—].*)?|"
    r"(?:figure|fig|caption|screenshot)\s*(?:description|caption)?\s*[:\-–—]\s*.+)\s*$",
    re.IGNORECASE,
)
FIG_PREFIX_RE = re.compile(r"^\s*fig(?:ure)?\s*\d+(?:\.\d+)?\s*[:\-–—]?\s*", re.IGNORECASE)
CAPTION_LABEL_RE = re.compile(r"^\s*(?:figure\s*description|screenshot\s*description|caption)\s*[:\-–—]\s*(.+)$", re.IGNORECASE)


def normalize_severity(raw: str) -> Optional[SeverityLevel]:
    if not raw:
        return None
    for pat, canonical in SEVERITY_PATTERNS:
        if pat.search(raw):
            return canonical  # type: ignore[return-value]
    return None


def _extract_images_from_element(elem, doc_part) -> List[Tuple[bytes, str, str]]:
    """Extract lossless image bytes, content_type, and filename from any paragraph/run element."""
    results: List[Tuple[bytes, str, str]] = []
    seen_rids = set()

    # Standard DrawingML <a:blip r:embed="rId...">
    for blip in elem.xpath('.//*[local-name()="blip"]'):
        rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        if rid and rid not in seen_rids and rid in doc_part.rels:
            seen_rids.add(rid)
            rel = doc_part.rels[rid]
            part = rel.target_part
            results.append((part.blob, part.content_type, part.partname.split("/")[-1]))

    # Legacy VML <v:imagedata r:id="rId...">
    for imgdata in elem.xpath('.//*[local-name()="imagedata"]'):
        rid = imgdata.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        if rid and rid not in seen_rids and rid in doc_part.rels:
            seen_rids.add(rid)
            rel = doc_part.rels[rid]
            part = rel.target_part
            results.append((part.blob, part.content_type, part.partname.split("/")[-1]))

    return results


def _build_screenshot_evidence(
    blob: bytes,
    content_type: str,
    filename: str,
    context_hint: str = "",
) -> ScreenshotEvidence:
    width, height = 0, 0
    try:
        with Image.open(io.BytesIO(blob)) as im:
            width, height = im.size
            if not content_type or content_type == "application/octet-stream":
                fmt = (im.format or "PNG").lower()
                content_type = f"image/{fmt}"
    except Exception:
        pass

    return ScreenshotEvidence(
        image_id=f"img_{uuid.uuid4().hex[:10]}",
        filename=filename,
        content_type=content_type or "image/png",
        width=width,
        height=height,
        size_bytes=len(blob),
        context_hint=context_hint,
        caption="",
        data_base64=base64.b64encode(blob).decode("ascii"),
    )


def _extract_figure_description(nearby_text: str) -> str:
    """Return explicit figure description from the POC document, or blank if none was provided."""
    text = re.sub(r"\s+", " ", (nearby_text or "")).strip()
    if not text:
        return ""
    m_cap = CAPTION_LABEL_RE.match(text)
    if m_cap:
        return m_cap.group(1).strip()
    if re.match(r"^\s*fig(?:ure)?\s*\d+(?:\.\d+)?\b", text, re.IGNORECASE):
        stripped = FIG_PREFIX_RE.sub("", text).strip(" :-–—")
        return stripped
    return text


def _is_heading_paragraph(p) -> bool:
    style_name = (p.style.name if p.style else "") or ""
    if style_name.startswith("Heading"):
        return True
    runs = [r for r in p.runs if r.text.strip()]
    if runs and all(r.bold for r in runs) and len(p.text.strip()) <= 160:
        return True
    return False


def _clean_title(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    cleaned = re.sub(r"^\d+[\.\)]\s*", "", cleaned)
    return cleaned.rstrip(".")


def extract_poc_documents(files: List[Tuple[str, bytes]], default_url: str = "") -> Dict[str, Any]:
    """
    Parse one or more POC DOCX files into structured FindingItems + extracted document metadata + warnings.
    Never invents technical evidence. Flags missing severity, ambiguous titles, and duplicates for manual review.
    """
    findings: List[FindingItem] = []
    warnings: List[str] = []
    extracted_metadata: Dict[str, str] = {}
    order_counter = 0

    for doc_name, raw_bytes in files:
        doc = Document(io.BytesIO(raw_bytes))
        doc_part = doc.part

        # Iterate body elements in exact document order (paragraphs + tables)
        body = doc._element.body
        para_map = {p._element: p for p in doc.paragraphs}
        tbl_map = {t._element: t for t in doc.tables}

        current_finding: Optional[FindingItem] = None
        preamble_lines: List[str] = []
        pending_title: Optional[str] = None
        pending_asset: str = ""
        pending_image_hint: str = ""

        def flush_current():
            nonlocal current_finding
            if current_finding is not None:
                findings.append(current_finding)
                current_finding = None

        def start_finding(title: str, severity: Optional[SeverityLevel], asset: str = ""):
            nonlocal order_counter, current_finding, pending_title, pending_asset, pending_image_hint
            flush_current()
            order_counter += 1
            fid = f"VAPT-{order_counter:03d}"
            cleaned_title = _clean_title(title) or f"Unnamed Finding {order_counter}"
            flags: List[str] = []
            if severity is None:
                flags.append("Missing Severity")
            if len(cleaned_title) < 4 or cleaned_title.lower().startswith("unnamed"):
                flags.append("Ambiguous Vulnerability Name")

            effective_asset = asset or pending_asset or extracted_metadata.get("application_url", "") or default_url
            current_finding = FindingItem(
                finding_id=fid,
                serial_number=order_counter,
                original_order=order_counter,
                title=cleaned_title,
                severity=severity,
                affected_asset=effective_asset,
                source_doc=doc_name,
                review_flags=flags,
                review_status="Needs Review" if flags else "Reviewed",
                bookmark_name=f"vapt_obs_{order_counter}",
            )
            pending_title = None
            pending_asset = ""
            pending_image_hint = ""

        for child in body:
            tag = child.tag.split("}")[-1]
            if tag == "p":
                p = para_map.get(child)
                if p is None:
                    continue
                raw_text = p.text or ""
                lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
                imgs = _extract_images_from_element(child, doc_part)

                if not lines and not imgs:
                    continue

                if not lines and imgs:
                    # Image-only paragraph attaches to pending_title or current_finding
                    if pending_title:
                        start_finding(pending_title, None, pending_asset)
                    if current_finding is not None:
                        for blob, ctype, fname in imgs:
                            hint = _extract_figure_description(pending_image_hint)
                            pending_image_hint = ""
                            current_finding.screenshots.append(
                                _build_screenshot_evidence(blob, ctype, fname, context_hint=hint)
                            )
                    else:
                        # Orphan screenshot before any finding
                        order_counter += 1
                        fid = f"VAPT-{order_counter:03d}"
                        ev = [
                            _build_screenshot_evidence(blob, ctype, fname, context_hint="")
                            for blob, ctype, fname in imgs
                        ]
                        current_finding = FindingItem(
                            finding_id=fid,
                            serial_number=order_counter,
                            original_order=order_counter,
                            title=f"Unlabeled POC Finding {order_counter}",
                            severity=None,
                            affected_asset=extracted_metadata.get("application_url", "") or default_url,
                            screenshots=ev,
                            source_doc=doc_name,
                            review_flags=["Missing Vulnerability Name", "Missing Severity"],
                            review_status="Needs Review",
                            bookmark_name=f"vapt_obs_{order_counter}",
                        )
                    continue

                # Process lines inside paragraph (handles both single-line and multi-line paragraphs like Title\nSeverity: Low)
                inline_title_candidate: Optional[str] = None
                inline_severity: Optional[SeverityLevel] = None
                inline_has_severity_line = False
                inline_asset = ""
                consumed_as_meta = False

                for ln in lines:
                    if SEPARATOR_RE.match(ln):
                        continue

                    if EVIDENCE_CONTEXT_RE.match(ln):
                        desc = _extract_figure_description(ln)
                        # If the immediately preceding image has no description and looks like a trailing caption (e.g. Fig 1: ...)
                        if (
                            current_finding is not None
                            and current_finding.screenshots
                            and not current_finding.screenshots[-1].context_hint
                            and not imgs
                            and not pending_image_hint
                            and (FIG_PREFIX_RE.match(ln) or CAPTION_LABEL_RE.match(ln))
                        ):
                            current_finding.screenshots[-1].context_hint = desc
                            consumed_as_meta = True
                            continue
                        if pending_title:
                            start_finding(pending_title, None, pending_asset)
                        if current_finding is not None:
                            pending_image_hint = desc
                            consumed_as_meta = True
                            continue

                    m_vuln = VULN_LABEL_RE.match(ln)
                    if m_vuln:
                        inline_title_candidate = m_vuln.group(1).strip()
                        continue

                    m_sev = SEVERITY_LINE_RE.match(ln)
                    if m_sev:
                        inline_has_severity_line = True
                        inline_severity = normalize_severity(m_sev.group(1))
                        continue

                    m_asset = ASSET_LINE_RE.match(ln)
                    if m_asset:
                        inline_asset = m_asset.group(1).strip()
                        if not extracted_metadata.get("application_url") and URL_ONLY_RE.match(inline_asset):
                            extracted_metadata["application_url"] = inline_asset
                        continue

                    if URL_ONLY_RE.match(ln) and current_finding is None:
                        extracted_metadata["application_url"] = ln
                        if pending_title and not extracted_metadata.get("application_name"):
                            if preamble_lines:
                                extracted_metadata["document_header"] = preamble_lines[0]
                            extracted_metadata["application_name"] = pending_title
                            pending_title = None
                        consumed_as_meta = True
                        continue

                    # Before any finding has started, short non-severity lines without images look like header metadata
                    if (
                        current_finding is None
                        and not any(SEVERITY_LINE_RE.match(x) for x in lines)
                        and not imgs
                        and len(preamble_lines) < 3
                        and not VULN_LABEL_RE.match(ln)
                        and (not _is_heading_paragraph(p) or len(ln) <= 45)
                    ):
                        preamble_lines.append(ln)
                        if len(preamble_lines) == 1:
                            extracted_metadata["document_header"] = ln
                        elif len(preamble_lines) == 2:
                            extracted_metadata["application_name"] = ln
                        consumed_as_meta = True
                        continue

                    # Otherwise, treat as a potential title or context note
                    if inline_title_candidate is None and not inline_has_severity_line:
                        inline_title_candidate = ln

                # Decide state transition from this paragraph
                if inline_title_candidate and inline_has_severity_line:
                    start_finding(inline_title_candidate, inline_severity, inline_asset)
                elif inline_has_severity_line and not inline_title_candidate:
                    if pending_title:
                        start_finding(pending_title, inline_severity, inline_asset)
                    elif current_finding is not None and current_finding.severity is None and not current_finding.screenshots:
                        current_finding.severity = inline_severity
                        if inline_severity is not None and "Missing Severity" in current_finding.review_flags:
                            current_finding.review_flags.remove("Missing Severity")
                            if not current_finding.review_flags:
                                current_finding.review_status = "Reviewed"
                    elif current_finding is not None:
                        # Severity line right after a finding title paragraph
                        current_finding.severity = inline_severity
                        if inline_severity is not None and "Missing Severity" in current_finding.review_flags:
                            current_finding.review_flags.remove("Missing Severity")
                            if not current_finding.review_flags:
                                current_finding.review_status = "Reviewed"
                elif inline_title_candidate and not consumed_as_meta:
                    # Could be a heading before "Severity: X" on next paragraph, or a finding with missing severity
                    if current_finding is None:
                        pending_title = inline_title_candidate
                        pending_asset = inline_asset
                    else:
                        # If previous finding already has screenshots OR this is clearly a new heading, start new finding
                        if current_finding.screenshots or _is_heading_paragraph(p) or VULN_LABEL_RE.match(lines[0]):
                            if pending_title:
                                start_finding(pending_title, None, pending_asset)
                            pending_title = inline_title_candidate
                            pending_asset = inline_asset
                        else:
                            # Context text inside current finding (e.g., "Request Evidence")
                            if inline_asset and not current_finding.affected_asset:
                                current_finding.affected_asset = inline_asset

                # Attach any images found in this same paragraph
                if imgs:
                    if pending_title:
                        start_finding(pending_title, None, pending_asset)
                    if current_finding is not None:
                        nearby = " ".join(
                            ln for ln in lines
                            if not VULN_LABEL_RE.match(ln)
                            and not SEVERITY_LINE_RE.match(ln)
                            and not ASSET_LINE_RE.match(ln)
                        )
                        desc = _extract_figure_description(pending_image_hint or nearby)
                        pending_image_hint = ""
                        for blob, ctype, fname in imgs:
                            current_finding.screenshots.append(
                                _build_screenshot_evidence(blob, ctype, fname, context_hint=desc)
                            )

            elif tag == "tbl":
                tbl = tbl_map.get(child)
                if tbl is None:
                    continue
                for row in tbl.rows:
                    cell_texts = [c.text.strip() for c in row.cells]
                    row_imgs: List[Tuple[bytes, str, str]] = []
                    for c in row.cells:
                        row_imgs.extend(_extract_images_from_element(c._element, doc_part))
                    joined = " ".join(cell_texts).lower()
                    if "vulnerability" in joined and "severity" in joined and not row_imgs:
                        continue  # Header row
                    # Extract title & severity from row cells
                    row_title = ""
                    row_sev: Optional[SeverityLevel] = None
                    for ct in cell_texts:
                        if not ct:
                            continue
                        sev_try = normalize_severity(ct) if len(ct) <= 30 else None
                        m_sev = SEVERITY_LINE_RE.match(ct)
                        if m_sev:
                            row_sev = normalize_severity(m_sev.group(1))
                        elif sev_try and not row_sev:
                            row_sev = sev_try
                        elif not row_title:
                            m_v = VULN_LABEL_RE.match(ct)
                            row_title = m_v.group(1) if m_v else ct
                    if row_title or row_imgs:
                        start_finding(row_title or f"Table Finding {order_counter + 1}", row_sev)
                        if current_finding is not None:
                            for blob, ctype, fname in row_imgs:
                                current_finding.screenshots.append(
                                    _build_screenshot_evidence(blob, ctype, fname, context_hint="")
                                )

        if pending_title:
            start_finding(pending_title, None, pending_asset)
        flush_current()

    # Post-extraction checks: duplicates & missing evidence
    seen_titles: Dict[str, int] = {}
    for f in findings:
        key = re.sub(r"[^a-z0-9]+", " ", f.title.lower()).strip()
        if key in seen_titles:
            f.is_duplicate = True
            if "Duplicate Vulnerability Name" not in f.review_flags:
                f.review_flags.append("Duplicate Vulnerability Name")
            f.review_status = "Needs Review"
            warnings.append(f"Potential duplicate finding detected: '{f.title}' ({f.finding_id}).")
        else:
            seen_titles[key] = 1

        if not f.screenshots:
            if "No Screenshot Evidence" not in f.review_flags:
                f.review_flags.append("No Screenshot Evidence")
            f.review_status = "Needs Review"
            warnings.append(f"No POC screenshot attached for '{f.title}' ({f.finding_id}).")

        if f.severity is None:
            warnings.append(f"Missing severity for '{f.title}' ({f.finding_id}) — flagged for manual review.")

    return {
        "findings": findings,
        "extracted_metadata": extracted_metadata,
        "warnings": warnings,
    }
