"""Sanitizes VAPT DOCX templates by stripping customer/Tata logos & branding while preserving all OOXML layout."""

import io
import re
import zipfile
from lxml import etree

from ..security import safe_xml_parser


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _strip_drawings_in_xml(xml_bytes: bytes) -> bytes:
    """Remove all w:drawing and w:pict elements from an OOXML header/footer/paragraph part."""
    parser = safe_xml_parser()
    root = etree.fromstring(xml_bytes, parser=parser)
    removed = 0
    for tag_name in ("drawing", "pict"):
        for elem in root.xpath(f'.//*[local-name()="{tag_name}"]'):
            parent = elem.getparent()
            if parent is not None:
                parent.remove(elem)
                removed += 1
    if removed == 0:
        return xml_bytes
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def _replace_text_in_xml_runs(xml_bytes: bytes, replacements: list[tuple[str, str]]) -> bytes:
    """Replace exact substrings in <w:t> nodes (and across split runs in paragraphs) plus shape attributes safely."""
    parser = safe_xml_parser()
    root = etree.fromstring(xml_bytes, parser=parser)
    changed = False

    # Pass 1: paragraph-level coalescing when a search phrase spans split <w:t> runs
    for p in root.xpath('.//*[local-name()="p"]'):
        t_nodes = p.xpath('.//*[local-name()="t"]')
        if not t_nodes:
            continue
        full = "".join(n.text or "" for n in t_nodes)
        if any(old in full for old, _ in replacements):
            updated = full
            for old, new in replacements:
                updated = updated.replace(old, new)
            if updated != full:
                # If all text is inside a single run or simple paragraph, replace cleanly in the matching runs
                # First try node-by-node; if a target spans nodes, coalesce into the node holding the start of the phrase
                node_changed = False
                for node in t_nodes:
                    if node.text:
                        nt = node.text
                        for old, new in replacements:
                            if old in nt:
                                nt = nt.replace(old, new)
                        if nt != node.text:
                            node.text = nt
                            if nt.startswith(" ") or nt.endswith(" "):
                                node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                            node_changed = True
                            changed = True
                after_node_pass = "".join(n.text or "" for n in t_nodes)
                if any(old in after_node_pass for old, _ in replacements):
                    # Split run detected: replace across runs in the paragraph by keeping first run's style
                    final_txt = after_node_pass
                    for old, new in replacements:
                        final_txt = final_txt.replace(old, new)
                    t_nodes[0].text = final_txt
                    if final_txt.startswith(" ") or final_txt.endswith(" "):
                        t_nodes[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    for extra_t in t_nodes[1:]:
                        extra_t.text = ""
                    changed = True

    for elem in root.iter():
        for attr in ("descr", "alt", "title", "name"):
            val = elem.attrib.get(attr)
            if val:
                new_val = val
                for old, new in replacements:
                    if old in new_val:
                        new_val = new_val.replace(old, new)
                if new_val != val:
                    elem.attrib[attr] = new_val
                    changed = True
        for attr in list(elem.attrib.keys()):
            if attr.endswith("}gfxdata") or attr == "o:gfxdata":
                del elem.attrib[attr]
                changed = True
    if not changed:
        return xml_bytes
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def _strip_cover_logo_from_document_xml(xml_bytes: bytes) -> bytes:
    """Remove the cover-page logo drawing from the first paragraphs before the report title."""
    parser = safe_xml_parser()
    root = etree.fromstring(xml_bytes, parser=parser)
    body = root.find(f"{{{W_NS}}}body")
    if body is None:
        return xml_bytes

    # Cover logo sits in the first few paragraphs before the Title paragraph ("Web Application Security Testing Report...")
    paragraphs = body.findall(f"{{{W_NS}}}p")
    for p in paragraphs[:6]:
        txt = "".join(t.text or "" for t in p.xpath('.//*[local-name()="t"]')).strip()
        if "Security Testing Report" in txt:
            break
        for tag_name in ("drawing", "pict"):
            for elem in p.xpath(f'.//*[local-name()="{tag_name}"]'):
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def sanitize_template_bytes(
    raw_docx: bytes,
    target_category: str = "Web Application Security Testing",
    target_methodology: str = "Black Box",
    owasp_rows: list[tuple[str, str, str]] | None = None,
    owasp_table_title: str | None = None,
) -> bytes:
    """
    Strip customer & Tata logos from headers, cover page, and footer branding text,
    neutralize vendor-specific body text, and optionally adapt cover/OWASP titles for starter templates.
    Preserves all fonts, margins, borders, Risk Rating icons, methodology graphics, charts, and styles.
    """
    in_buf = io.BytesIO(raw_docx)
    out_buf = io.BytesIO()

    text_replacements = [
        ("CERT-In Audit report format: Version 1.0", "VAPT Audit Report Format: Version 1.0"),
        ("CERT-In", "VAPT"),
        ("CERTIN", "VAPT"),
        ("Tata Communications - Restricted", "Confidential - Security Assessment Report"),
        ("Tata Communications VAPT Team", "Security Assessment Team"),
        ("Tata Communication Security Testing Team", "Security Assessment Team"),
        ("Tata Comm. Team", "Assessment Team"),
        ("Tata Comm. team", "Assessment Team"),
        ("Tata Comm.  team", "Assessment Team"),
        ("TATA COMM.", "The Assessment Team"),
        ("Tata Comm.", "The Assessment Team"),
        ("Tata Comm", "The Assessment Team"),
        ("Tata comm", "The Assessment Team"),
        ("The Assessment Team Team", "The Assessment Team"),
        ("The Assessment Team  team", "The Assessment Team"),
        ("The Assessment Team team", "The Assessment Team"),
        ("Aishwarya Rath", "Lead Security Reviewer"),
        ("Web Application Web application", "Web Application"),
    ]

    # Category/methodology cover adjustments
    if target_category == "Web Application Security Testing":
        cat_short = "Web Application"
        cat_desc = "Web application"
    elif target_category == "Mobile Application Security Testing":
        cat_short = "Mobile Application"
        cat_desc = "Mobile application"
    else:
        cat_short = "API"
        cat_desc = "API"

    if target_methodology == "Black Box":
        meth_label = "Black Box"
        meth_sentence = (
            "Our methodology will determine if vulnerabilities exist in an application by testing "
            "application workflow, platform, and host server without prior internal source or architecture "
            "knowledge, following a Black Box methodology."
        )
    else:
        meth_label = "Grey Box"
        meth_sentence = (
            "Our methodology will determine if vulnerabilities exist in an application by testing "
            "application workflow, platform, and host server. Our methodology is a combination of "
            "Black Box and White Box; hence it is a Grey Box methodology."
        )

    with zipfile.ZipFile(in_buf, "r") as zin, zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            name = item.filename

            if re.match(r"^word/header\d+\.xml$", name):
                # Strip all customer & Tata logos from headers (preserving <Confidential> watermark text)
                data = _strip_drawings_in_xml(data)
            elif re.match(r"^word/footer\d+\.xml$", name):
                data = _replace_text_in_xml_runs(data, text_replacements)
            elif name == "word/document.xml":
                data = _strip_cover_logo_from_document_xml(data)
                data = _replace_text_in_xml_runs(data, text_replacements)
                data = _adapt_document_category_methodology(
                    data,
                    cat_short=cat_short,
                    cat_desc=cat_desc,
                    meth_label=meth_label,
                    meth_sentence=meth_sentence,
                    owasp_rows=owasp_rows,
                    owasp_table_title=owasp_table_title,
                )

            zout.writestr(item, data)

    return out_buf.getvalue()


def _set_paragraph_text_preserving_first_run(p_elem, new_text: str) -> None:
    """Replace all text in a paragraph element while preserving the first run's rPr formatting."""
    runs = p_elem.findall(f"{{{W_NS}}}r")
    if not runs:
        r = etree.SubElement(p_elem, f"{{{W_NS}}}r")
        t = etree.SubElement(r, f"{{{W_NS}}}t")
        t.text = new_text
        return
    # Keep first run's rPr, clear other runs' text
    first_r = runs[0]
    for r in runs[1:]:
        p_elem.remove(r)
    for t in first_r.findall(f"{{{W_NS}}}t"):
        first_r.remove(t)
    t = etree.SubElement(first_r, f"{{{W_NS}}}t")
    t.text = new_text
    if new_text.startswith(" ") or new_text.endswith(" "):
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _adapt_document_category_methodology(
    xml_bytes: bytes,
    cat_short: str,
    cat_desc: str,
    meth_label: str,
    meth_sentence: str,
    owasp_rows: list[tuple[str, str, str]] | None = None,
    owasp_table_title: str | None = None,
) -> bytes:
    parser = safe_xml_parser()
    root = etree.fromstring(xml_bytes, parser=parser)
    body = root.find(f"{{{W_NS}}}body")
    if body is None:
        return xml_bytes

    for p in body.findall(f"{{{W_NS}}}p"):
        txt = "".join(t.text or "" for t in p.xpath('.//*[local-name()="t"]'))
        if "Security Testing Report for" in txt:
            _set_paragraph_text_preserving_first_run(
                p, f"{cat_short} Security Testing Report for CUSTNAME-APPNAME ({meth_label})"
            )
        elif "Our methodology will determine if vulnerabilities exist" in txt:
            _set_paragraph_text_preserving_first_run(p, meth_sentence)
        elif "The objective of this assessment is to observe potential vulnerabilities" in txt and cat_short != "Web Application":
            _set_paragraph_text_preserving_first_run(
                p,
                f"The objective of this assessment is to observe potential vulnerabilities that may compromise "
                f"the security of CUSTNAME-APPNAME {cat_short}. The {cat_desc} security testing is conducted "
                f"using commercial tools, open-source tools, and manual testing methods to uncover any security "
                f"loopholes that could jeopardize its intended purpose.",
            )
        elif "OWASP Top 10 Vulnerabilities vs Application State" in txt and owasp_table_title:
            _set_paragraph_text_preserving_first_run(p, owasp_table_title)

    # Adapt cover Type of Audit table & OWASP table if needed
    tables = body.findall(f"{{{W_NS}}}tbl")
    if tables:
        # T0: cover metadata table
        t0 = tables[0]
        for tr in t0.findall(f"{{{W_NS}}}tr"):
            tcs = tr.findall(f"{{{W_NS}}}tc")
            if len(tcs) >= 2:
                label = "".join(t.text or "" for t in tcs[0].xpath('.//*[local-name()="t"]')).strip()
                if label == "Type of Audit":
                    p = tcs[1].find(f"{{{W_NS}}}p")
                    if p is not None:
                        _set_paragraph_text_preserving_first_run(
                            p, f"CUSTNAME-APPNAME {cat_short} Security Testing"
                        )

        # T6: OWASP table
        if owasp_rows and len(tables) > 6:
            t6 = tables[6]
            trs = t6.findall(f"{{{W_NS}}}tr")
            if trs:
                hdr_cells = trs[0].findall(f"{{{W_NS}}}tc")
                if len(hdr_cells) >= 3 and owasp_table_title:
                    hp = hdr_cells[1].find(f"{{{W_NS}}}p")
                    if hp is not None:
                        _set_paragraph_text_preserving_first_run(hp, owasp_table_title)
                for idx, row_vals in enumerate(owasp_rows, start=1):
                    if idx < len(trs):
                        tcs = trs[idx].findall(f"{{{W_NS}}}tc")
                        for ci, val in enumerate(row_vals[: len(tcs)]):
                            cp = tcs[ci].find(f"{{{W_NS}}}p")
                            if cp is not None:
                                _set_paragraph_text_preserving_first_run(cp, val)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")
