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
                # Check if replacing inside individual <w:t> nodes matches paragraph-level result cleanly
                node_result = ""
                for node in t_nodes:
                    nt = node.text or ""
                    for old, new in replacements:
                        nt = nt.replace(old, new)
                    node_result += nt
                if node_result == updated:
                    for node in t_nodes:
                        if node.text:
                            nt = node.text
                            for old, new in replacements:
                                nt = nt.replace(old, new)
                            if nt != node.text:
                                node.text = nt
                                if nt.startswith(" ") or nt.endswith(" "):
                                    node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                                changed = True
                else:
                    # Split-run phrase spans multiple <w:t> nodes: coalesce onto first text node cleanly
                    t_nodes[0].text = updated
                    if updated.startswith(" ") or updated.endswith(" "):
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
    """Remove cover-page logo drawings from paragraphs before the report title."""
    parser = safe_xml_parser()
    root = etree.fromstring(xml_bytes, parser=parser)
    body = root.find(f"{{{W_NS}}}body")
    if body is None:
        return xml_bytes

    # Cover logo sits in early paragraphs before the Title paragraph ("...Security Testing Report...")
    paragraphs = body.findall(f"{{{W_NS}}}p")
    for p in paragraphs[:15]:
        txt = "".join(t.text or "" for t in p.xpath('.//*[local-name()="t"]')).strip()
        if "Security Testing Report" in txt or "Document Control" in txt:
            break
        for tag_name in ("drawing", "pict"):
            for elem in p.xpath(f'.//*[local-name()="{tag_name}"]'):
                parent = elem.getparent()
                if parent is not None:
                    parent.remove(elem)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def _sanitize_docprops_or_rels(xml_bytes: bytes) -> bytes:
    """Clean author/company metadata, SharePoint HLinks history, and external rels in docProps/rels XML."""
    parser = safe_xml_parser()
    root = etree.fromstring(xml_bytes, parser=parser)
    changed = False
    # Remove Microsoft Word cached hyperlink history (<HLinks>) which can store internal SharePoint/OneDrive URLs
    for hlinks in root.xpath('.//*[local-name()="HLinks"]'):
        parent = hlinks.getparent()
        if parent is not None:
            parent.remove(hlinks)
            changed = True

    props_repl = [
        ("Victor Azariah", "Security Assessment Team"),
        ("Aishwarya Rath", "Lead Security Reviewer"),
        ("Tata Communications", "Security Assessment Team"),
        ("Tata Comm", "Security Assessment Team"),
        ("Tata", "Assessment"),
        ("CERT-In", "VAPT"),
        ("CERTIN", "VAPT"),
    ]
    for el in root.iter():
        if el.text:
            new_t = el.text
            for old, new in props_repl:
                if old.lower() in new_t.lower():
                    new_t = re.sub(re.escape(old), new, new_t, flags=re.IGNORECASE)
            if new_t != el.text:
                el.text = new_t
                changed = True
        target = el.attrib.get("Target")
        if target and any(d in target.lower() for d in ("bdo.in", "tata", "sitinetworks", "playtop", "sharepoint")):
            el.attrib["Target"] = "https://owasp.org/"
            changed = True
    if not changed:
        return xml_bytes
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")


def sanitize_template_bytes(
    raw_docx: bytes,
    target_category: str = "Web Application Security Testing",
    target_methodology: str = "Black Box",
    owasp_rows: list[tuple[str, str, str]] | None = None,
    owasp_table_title: str | None = None,
) -> bytes:
    """
    Strip customer & Tata logos from headers, cover page, docProps, and footer branding text,
    neutralize vendor/sample-specific body text, and adapt cover/OWASP titles for all 6 templates.
    Preserves all fonts, margins, borders, Risk Rating icons, methodology graphics, charts, and styles.
    """
    in_buf = io.BytesIO(raw_docx)
    out_buf = io.BytesIO()

    text_replacements = [
        ("CERT-In Audit report format: Version 1.0", "VAPT Audit Report Format: Version 1.0"),
        ("CERT-In", "VAPT"),
        ("CERTIN", "VAPT"),
        ("Tata Communications - Restricted", "Confidential - Security Assessment Report"),
        ("Tata Communications – Restricted", "Confidential - Security Assessment Report"),
        ("Restricted Restricted", "Confidential - Security Assessment Report"),
        ("Tata Communications VAPT Team", "Security Assessment Team"),
        ("Tata Communication Security Testing Team", "Security Assessment Team"),
        ("Tata Communications", "Security Assessment Team"),
        ("Tata Comm. Team", "Assessment Team"),
        ("Tata Comm. team", "Assessment Team"),
        ("Tata Comm.  team", "Assessment Team"),
        ("TATA COMM.", "The Assessment Team"),
        ("TATA Comm.", "The Assessment Team"),
        ("Tata Comm.", "The Assessment Team"),
        ("Tata Comm", "The Assessment Team"),
        ("Tata comm", "The Assessment Team"),
        ("The Assessment Team Team", "The Assessment Team"),
        ("The Assessment Team  team", "The Assessment Team"),
        ("The Assessment Team team", "The Assessment Team"),
        ("Victor Azariah", ""),
        ("Aishwarya Rath", ""),
        # Sample customer names / app identifiers across attached reference templates
        ("Somany - Ewaybill API", "CUSTNAME-APPNAME API"),
        ("Somany - Ewaybill", "CUSTNAME-APPNAME"),
        ("Somany", "CUSTNAME"),
        ("CustName AppName iOS Mobile-application", "CUSTNAME-APPNAME iOS Mobile-application"),
        ("CustName AppName Android Mobile-application", "CUSTNAME-APPNAME Android Mobile-application"),
        ("CustName AppName", "CUSTNAME-APPNAME"),
        ("Custname-APPLICATION NAME", "CUSTNAME-APPNAME"),
        ("CUSTNAME - AppName", "CUSTNAME-APPNAME"),
        ("APPL NAME    ", "CUSTNAME-APPNAME "),
        ("APPL NAME", "CUSTNAME-APPNAME"),
        ("APP NAME", "CUSTNAME-APPNAME"),
        ("https://ewaybillapi.bdo.in", "https://target-api.example.com"),
        ("https://api.AppName.in/metadata/clientconfig", "https://target-api.example.com"),
        ("https://api.AppName.in", "https://target-api.example.com"),
        ("https://testdomain.com", "https://target-app.example.com"),
        ("com.sitinetworks.playtopMagic-20260103034.ipa", "target-app.ipa"),
        ("com.appname-20260103034.ipa", "target-app.ipa"),
        ("Playtop Magic_1.3.415.apk", "target-app.apk"),
        ("Test.apk", "target-app.apk"),
        ("Web Application Web application", "Web Application"),
    ]

    if target_category == "Web Application Security Testing":
        cat_short = "Web Application"
        cat_desc = "Web application"
    elif target_category == "Mobile Application Security Testing":
        cat_short = "Mobile Application"
        cat_desc = "Mobile application"
    else:
        cat_short = "Web Services"
        cat_desc = "Web Services"

    if target_methodology == "iOS":
        meth_label = "iOS"
        meth_sentence = (
            "Our methodology is designed to identify vulnerabilities within the iOS mobile application "
            "by evaluating its binary, local storage, network traffic, authentication flows, and backend APIs."
        )
    elif target_methodology == "Android":
        meth_label = "Android"
        meth_sentence = (
            "Our methodology is designed to identify vulnerabilities within the Android mobile application "
            "by evaluating its APK package, components, local storage, network traffic, and backend APIs."
        )
    elif target_methodology == "Black Box":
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
                data = _replace_text_in_xml_runs(data, text_replacements)
            elif re.match(r"^word/footer\d+\.xml$", name):
                data = _replace_text_in_xml_runs(data, text_replacements)
            elif name in ("docProps/core.xml", "docProps/app.xml", "word/_rels/document.xml.rels"):
                data = _sanitize_docprops_or_rels(data)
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

    paragraphs = body.findall(f"{{{W_NS}}}p")
    for idx, p in enumerate(paragraphs):
        txt = "".join(t.text or "" for t in p.xpath('.//*[local-name()="t"]')).strip()
        if "Security Testing Report for" in txt:
            # Handle both single-paragraph titles and 2-line API cover titles
            next_p = paragraphs[idx + 1] if idx + 1 < len(paragraphs) else None
            next_txt = (
                "".join(t.text or "" for t in next_p.xpath('.//*[local-name()="t"]')).strip()
                if next_p is not None
                else ""
            )
            if txt.endswith("for") and next_p is not None and next_txt:
                _set_paragraph_text_preserving_first_run(p, f"{cat_short} Security Testing Report for")
                _set_paragraph_text_preserving_first_run(next_p, f"CUSTNAME-APPNAME ({meth_label})")
            else:
                _set_paragraph_text_preserving_first_run(
                    p, f"{cat_short} Security Testing Report for CUSTNAME-APPNAME ({meth_label})"
                )
        elif "Our methodology will determine if vulnerabilities exist" in txt:
            _set_paragraph_text_preserving_first_run(p, meth_sentence)
        elif "The objective of this assessment is to observe potential vulnerabilities" in txt and cat_short == "Mobile Application":
            _set_paragraph_text_preserving_first_run(
                p,
                f"The objective of this assessment is to observe potential vulnerabilities that may compromise "
                f"the security of CUSTNAME-APPNAME {meth_label} mobile application. The application security testing is "
                f"conducted using commercial tools, open-source tools, and manual testing methods to uncover any security "
                f"loopholes that could jeopardize its intended purpose.",
            )
        elif "OWASP Top 10 Vulnerabilities vs Application State" in txt and owasp_table_title:
            _set_paragraph_text_preserving_first_run(p, owasp_table_title)

    # Adapt cover Type of Audit table & OWASP table dynamically by header text
    tables = body.findall(f"{{{W_NS}}}tbl")
    for tbl in tables:
        trs = tbl.findall(f"{{{W_NS}}}tr")
        if not trs:
            continue
        r0_text = " ".join(
            "".join(t.text or "" for t in tc.xpath('.//*[local-name()="t"]')).strip()
            for tc in trs[0].findall(f"{{{W_NS}}}tc")
        )
        if "Report Release Date" in r0_text:
            for tr in trs:
                tcs = tr.findall(f"{{{W_NS}}}tc")
                if len(tcs) >= 2:
                    label = "".join(t.text or "" for t in tcs[0].xpath('.//*[local-name()="t"]')).strip()
                    if label == "Type of Audit":
                        p = tcs[1].find(f"{{{W_NS}}}p")
                        if p is not None:
                            _set_paragraph_text_preserving_first_run(
                                p, f"CUSTNAME-APPNAME {cat_short} Security Testing"
                            )
        elif owasp_rows and ("Application Status" in r0_text or "Web Service Status" in r0_text):
            hdr_cells = trs[0].findall(f"{{{W_NS}}}tc")
            if len(hdr_cells) >= 3 and owasp_table_title:
                hp = hdr_cells[1].find(f"{{{W_NS}}}p")
                if hp is not None:
                    _set_paragraph_text_preserving_first_run(hp, owasp_table_title)
            for idx_r, row_vals in enumerate(owasp_rows, start=1):
                if idx_r < len(trs):
                    tcs = trs[idx_r].findall(f"{{{W_NS}}}tc")
                    for ci, val in enumerate(row_vals[: len(tcs)]):
                        cp = tcs[ci].find(f"{{{W_NS}}}p")
                        if cp is not None:
                            _set_paragraph_text_preserving_first_run(cp, val)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")
