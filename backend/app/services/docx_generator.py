"""OOXML Template Preservation Engine: populates VAPT DOCX templates while keeping all styles, layouts, charts, and internal hyperlinks."""

import base64
from copy import deepcopy
import io
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import zipfile

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from lxml import etree
import openpyxl
from PIL import Image

from ..schemas import FindingItem, OwaspCategorySummary, ReportMetadataInput, SeverityStats
from ..security import safe_xml_parser
from .severity_engine import compute_severity_stats


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

PRINTABLE_LANDSCAPE_WIDTH_DXA = 14400

SEVERITY_COLORS = {
    "Critical": {"bg": "C00000", "fg": "FFFFFF"},
    "High": {"bg": "FF0000", "fg": "FFFFFF"},
    "Medium": {"bg": "FFC000", "fg": "000000"},
    "Low": {"bg": "00B0F0", "fg": "000000"},
    "Informational": {"bg": "7030A0", "fg": "FFFFFF"},
}


class BookmarkIdAllocator:
    def __init__(self, start: int = 500):
        self._val = start

    def next_id(self) -> str:
        self._val += 1
        return str(self._val)


def _para_text(p_elem) -> str:
    return "".join(t.text or "" for t in p_elem.xpath('.//*[local-name()="t"]'))


def _clean_rpr(
    rPr,
    color_hex: Optional[str] = None,
    bold: Optional[bool] = None,
    font_sz: Optional[str] = None,
    keep_underline: bool = False,
) -> None:
    """Normalize run properties to avoid broken styles/colors/underline inherited from template samples."""
    for old_rs in rPr.findall(qn("w:rStyle")):
        rPr.remove(old_rs)
    for old_lang in rPr.findall(qn("w:lang")):
        rPr.remove(old_lang)
    if not keep_underline:
        for old_u in rPr.findall(qn("w:u")):
            rPr.remove(old_u)

    if rPr.find(qn("w:rFonts")) is None:
        rFonts = OxmlElement("w:rFonts")
        rFonts.set(qn("w:ascii"), "Times New Roman")
        rFonts.set(qn("w:hAnsi"), "Times New Roman")
        rFonts.set(qn("w:cs"), "Times New Roman")
        rPr.insert(0, rFonts)

    if color_hex is not None:
        for old_c in rPr.findall(qn("w:color")):
            rPr.remove(old_c)
        c_el = OxmlElement("w:color")
        c_el.set(qn("w:val"), color_hex)
        rPr.append(c_el)

    if bold is not None:
        for old_b in rPr.findall(qn("w:b")):
            rPr.remove(old_b)
        for old_bcs in rPr.findall(qn("w:bCs")):
            rPr.remove(old_bcs)
        if bold:
            rPr.append(OxmlElement("w:b"))

    if font_sz is not None:
        for old_sz in rPr.findall(qn("w:sz")):
            rPr.remove(old_sz)
        for old_szcs in rPr.findall(qn("w:szCs")):
            rPr.remove(old_szcs)
        sz_el = OxmlElement("w:sz")
        sz_el.set(qn("w:val"), font_sz)
        szcs_el = OxmlElement("w:szCs")
        szcs_el.set(qn("w:val"), font_sz)
        rPr.append(sz_el)
        rPr.append(szcs_el)


def _normalize_cell_paragraph(p_elem, align: Optional[str] = None, font_sz: Optional[str] = None) -> None:
    """Clear broken paragraph indents, huge spacing, tabs, and justified 'both' alignment inside table cells."""
    pPr = p_elem.find(qn("w:pPr"))
    if pPr is None:
        pPr = OxmlElement("w:pPr")
        p_elem.insert(0, pPr)

    for tag in ("w:ind", "w:tabs"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)

    for old_sp in pPr.findall(qn("w:spacing")):
        pPr.remove(old_sp)
    sp = OxmlElement("w:spacing")
    sp.set(qn("w:before"), "0")
    sp.set(qn("w:after"), "0")
    sp.set(qn("w:line"), "240")
    sp.set(qn("w:lineRule"), "auto")
    pPr.append(sp)

    if align is not None:
        for old_jc in pPr.findall(qn("w:jc")):
            pPr.remove(old_jc)
        jc = OxmlElement("w:jc")
        jc.set(qn("w:val"), align)
        pPr.append(jc)
    else:
        for old_jc in pPr.findall(qn("w:jc")):
            if old_jc.get(qn("w:val")) == "both":
                old_jc.set(qn("w:val"), "left")

    p_rpr = pPr.find(qn("w:rPr"))
    if p_rpr is not None:
        _clean_rpr(p_rpr, font_sz=font_sz)


def _remove_cell_nowrap(tc_elem) -> None:
    tcPr = tc_elem.find(qn("w:tcPr"))
    if tcPr is not None:
        for nw in tcPr.findall(qn("w:noWrap")):
            tcPr.remove(nw)


def _set_cell_margins(tc_elem, top: int = 80, bottom: int = 80, left: int = 100, right: int = 100) -> None:
    tcPr = tc_elem.find(qn("w:tcPr"))
    if tcPr is None:
        tcPr = OxmlElement("w:tcPr")
        tc_elem.insert(0, tcPr)
    for old_mar in tcPr.findall(qn("w:tcMar")):
        tcPr.remove(old_mar)
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        tcMar.append(el)
    tcPr.append(tcMar)


def _set_cell_valign(tc_elem, valign: str = "center") -> None:
    tcPr = tc_elem.find(qn("w:tcPr"))
    if tcPr is None:
        tcPr = OxmlElement("w:tcPr")
        tc_elem.insert(0, tcPr)
    for old_va in tcPr.findall(qn("w:vAlign")):
        tcPr.remove(old_va)
    va = OxmlElement("w:vAlign")
    va.set(qn("w:val"), valign)
    tcPr.append(va)


def _normalize_table_layout(
    tbl_elem,
    col_widths: List[int],
    tbl_ind: int = 0,
    header_repeat: bool = False,
) -> None:
    """Enforce fixed table layout, grid column widths, and cell widths within page margins."""
    tblPr = tbl_elem.find(qn("w:tblPr"))
    if tblPr is None:
        tblPr = OxmlElement("w:tblPr")
        tbl_elem.insert(0, tblPr)

    for tag in ("w:tblW", "w:tblLayout", "w:tblInd"):
        for el in tblPr.findall(qn(tag)):
            tblPr.remove(el)

    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(sum(col_widths)))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)

    tblLayout = OxmlElement("w:tblLayout")
    tblLayout.set(qn("w:type"), "fixed")
    tblPr.append(tblLayout)

    tblInd = OxmlElement("w:tblInd")
    tblInd.set(qn("w:w"), str(tbl_ind))
    tblInd.set(qn("w:type"), "dxa")
    tblPr.append(tblInd)

    tblGrid = tbl_elem.find(qn("w:tblGrid"))
    if tblGrid is None:
        tblGrid = OxmlElement("w:tblGrid")
        tblPr.addnext(tblGrid)
    for gc in list(tblGrid.findall(qn("w:gridCol"))):
        tblGrid.remove(gc)
    for w in col_widths:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(w))
        tblGrid.append(gc)

    for r_idx, tr in enumerate(tbl_elem.findall(qn("w:tr"))):
        if header_repeat and r_idx == 0:
            trPr = tr.find(qn("w:trPr"))
            if trPr is None:
                trPr = OxmlElement("w:trPr")
                tr.insert(0, trPr)
            if trPr.find(qn("w:tblHeader")) is None:
                trPr.append(OxmlElement("w:tblHeader"))
            if trPr.find(qn("w:cantSplit")) is None:
                trPr.append(OxmlElement("w:cantSplit"))

        tcs = tr.findall(qn("w:tc"))
        if len(tcs) == len(col_widths):
            for c_idx, tc in enumerate(tcs):
                tcPr = tc.find(qn("w:tcPr"))
                if tcPr is None:
                    tcPr = OxmlElement("w:tcPr")
                    tc.insert(0, tcPr)
                for old_w in tcPr.findall(qn("w:tcW")):
                    tcPr.remove(old_w)
                tcW = OxmlElement("w:tcW")
                tcW.set(qn("w:w"), str(col_widths[c_idx]))
                tcW.set(qn("w:type"), "dxa")
                tcPr.insert(0, tcW)
                _remove_cell_nowrap(tc)


def _set_para_text_keep_style(
    p_elem,
    new_text: str,
    color_hex: Optional[str] = None,
    bold: Optional[bool] = None,
    font_sz: Optional[str] = None,
    clean_inherit: bool = False,
) -> None:
    """Replace paragraph text while preserving paragraph properties and first run's font/size/style."""
    runs = p_elem.findall(qn("w:r"))
    first_rpr = None
    if runs:
        rpr = runs[0].find(qn("w:rPr"))
        if rpr is not None:
            first_rpr = deepcopy(rpr)
        for r in runs:
            p_elem.remove(r)
    for h in p_elem.findall(qn("w:hyperlink")):
        p_elem.remove(h)

    r = OxmlElement("w:r")
    if first_rpr is not None:
        rPr = first_rpr
    else:
        rPr = OxmlElement("w:rPr")
        rFonts = OxmlElement("w:rFonts")
        rFonts.set(qn("w:ascii"), "Times New Roman")
        rFonts.set(qn("w:hAnsi"), "Times New Roman")
        rFonts.set(qn("w:cs"), "Times New Roman")
        rPr.append(rFonts)

    if clean_inherit:
        _clean_rpr(
            rPr,
            color_hex=color_hex if color_hex is not None else "000000",
            bold=bold,
            font_sz=font_sz,
            keep_underline=False,
        )
    else:
        if color_hex:
            for old_c in rPr.findall(qn("w:color")):
                rPr.remove(old_c)
            c_el = OxmlElement("w:color")
            c_el.set(qn("w:val"), color_hex)
            rPr.append(c_el)

        if bold is not None:
            for old_b in rPr.findall(qn("w:b")):
                rPr.remove(old_b)
            for old_bcs in rPr.findall(qn("w:bCs")):
                rPr.remove(old_bcs)
            if bold:
                rPr.append(OxmlElement("w:b"))

        if font_sz is not None:
            for old_sz in rPr.findall(qn("w:sz")):
                rPr.remove(old_sz)
            for old_szcs in rPr.findall(qn("w:szCs")):
                rPr.remove(old_szcs)
            sz_el = OxmlElement("w:sz")
            sz_el.set(qn("w:val"), font_sz)
            szcs_el = OxmlElement("w:szCs")
            szcs_el.set(qn("w:val"), font_sz)
            rPr.append(sz_el)
            rPr.append(szcs_el)

    r.append(rPr)
    lines = new_text.split("\n")
    for idx, line in enumerate(lines):
        if idx > 0:
            r.append(OxmlElement("w:br"))
        t = OxmlElement("w:t")
        t.text = line
        if line.startswith(" ") or line.endswith(" "):
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        r.append(t)
    p_elem.append(r)


def _set_cell_text(
    tc_elem,
    text: str,
    bg_hex: Optional[str] = None,
    fg_hex: Optional[str] = None,
    bold: Optional[bool] = None,
    align: Optional[str] = None,
    font_sz: Optional[str] = None,
    clean_style: bool = False,
) -> None:
    """Update a table cell's first paragraph while preserving borders/widths and normalizing wrapping."""
    _remove_cell_nowrap(tc_elem)
    paras = tc_elem.findall(qn("w:p"))
    if not paras:
        p = OxmlElement("w:p")
        tc_elem.append(p)
        paras = [p]
    for extra in paras[1:]:
        tc_elem.remove(extra)

    if clean_style:
        _normalize_cell_paragraph(paras[0], align=align, font_sz=font_sz)
    elif align is not None:
        _normalize_cell_paragraph(paras[0], align=align, font_sz=font_sz)

    _set_para_text_keep_style(
        paras[0],
        text,
        color_hex=fg_hex,
        bold=bold,
        font_sz=font_sz,
        clean_inherit=clean_style,
    )

    if bg_hex is not None:
        tcPr = tc_elem.find(qn("w:tcPr"))
        if tcPr is None:
            tcPr = OxmlElement("w:tcPr")
            tc_elem.insert(0, tcPr)
        for old_shd in tcPr.findall(qn("w:shd")):
            tcPr.remove(old_shd)
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), bg_hex)
        tcPr.append(shd)


def _add_internal_bookmark_to_paragraph(p_elem, bookmark_name: str, allocator: BookmarkIdAllocator) -> None:
    """Wrap the paragraph's content in <w:bookmarkStart> / <w:bookmarkEnd> while preserving existing TOC bookmarks."""
    removed_ids = set()
    for b in list(p_elem.findall(qn("w:bookmarkStart"))):
        bname = b.get(qn("w:name")) or ""
        if bname.startswith("vapt_"):
            removed_ids.add(b.get(qn("w:id")))
            p_elem.remove(b)
    for b in list(p_elem.findall(qn("w:bookmarkEnd"))):
        if b.get(qn("w:id")) in removed_ids:
            p_elem.remove(b)

    bm_id = allocator.next_id()
    bm_start = OxmlElement("w:bookmarkStart")
    bm_start.set(qn("w:id"), bm_id)
    bm_start.set(qn("w:name"), bookmark_name)

    bm_end = OxmlElement("w:bookmarkEnd")
    bm_end.set(qn("w:id"), bm_id)

    pPr = p_elem.find(qn("w:pPr"))
    insert_idx = 1 if pPr is not None else 0
    p_elem.insert(insert_idx, bm_start)
    p_elem.append(bm_end)


def _set_cell_internal_hyperlink(
    tc_elem,
    display_text: str,
    anchor_name: str,
    fg_hex: str = "0563C1",
    font_sz: str = "20",
) -> None:
    """Populate a table cell with a clickable offline Word internal hyperlink (<w:hyperlink w:anchor=...>)."""
    _remove_cell_nowrap(tc_elem)
    _set_cell_margins(tc_elem)
    _set_cell_valign(tc_elem, "center")

    paras = tc_elem.findall(qn("w:p"))
    if not paras:
        p = OxmlElement("w:p")
        tc_elem.append(p)
        paras = [p]
    for extra in paras[1:]:
        tc_elem.remove(extra)

    p_elem = paras[0]
    _normalize_cell_paragraph(p_elem, align="center", font_sz=font_sz)

    first_rpr = None
    runs = p_elem.findall(qn("w:r"))
    if runs:
        rpr = runs[0].find(qn("w:rPr"))
        if rpr is not None:
            first_rpr = deepcopy(rpr)
        for r in runs:
            p_elem.remove(r)
    for h in p_elem.findall(qn("w:hyperlink")):
        p_elem.remove(h)

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("w:anchor"), anchor_name)
    hyperlink.set(qn("w:history"), "1")

    r = OxmlElement("w:r")
    rPr = first_rpr if first_rpr is not None else OxmlElement("w:rPr")
    _clean_rpr(rPr, color_hex=fg_hex, bold=True, font_sz=font_sz, keep_underline=False)
    u_el = OxmlElement("w:u")
    u_el.set(qn("w:val"), "single")
    rPr.append(u_el)
    r.append(rPr)

    t = OxmlElement("w:t")
    t.text = display_text
    r.append(t)
    hyperlink.append(r)
    p_elem.append(hyperlink)


def _find_table_by_header(doc: Document, keyword: str):
    for tbl in doc.tables:
        if tbl.rows:
            row0_text = " ".join(c.text.strip().lower() for c in tbl.rows[0].cells)
            if keyword.lower() in row0_text:
                return tbl
    return None


def _replace_global_placeholders(doc: Document, cust_app: str, cust_name: str, app_name: str) -> None:
    """Replace CUSTNAME-APPNAME, CUSTNAME, and APPNAME placeholders in body paragraphs and tables."""
    def _clean(txt: str) -> str:
        out = txt.replace("CUSTNAME-APPNAME", cust_app)
        out = out.replace("CUSTNAME - APPNAME", cust_app)
        out = out.replace("CUSTNAME", cust_name)
        out = out.replace("APPNAME", app_name)
        return out

    for p in doc.paragraphs:
        txt = p.text
        if txt:
            new_txt = _clean(txt)
            if new_txt != txt:
                _set_para_text_keep_style(p._element, new_txt)

    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    txt = p.text
                    if txt:
                        new_txt = _clean(txt)
                        if new_txt != txt:
                            _set_para_text_keep_style(p._element, new_txt)


def _update_cover_and_control_tables(doc: Document, meta: ReportMetadataInput, report_code: str) -> None:
    cat_short = (
        "Web Application"
        if meta.assessment_category.startswith("Web")
        else "Mobile Application"
        if meta.assessment_category.startswith("Mobile")
        else "Web Services"
    )
    cust_app = f"{meta.customer_name}-{meta.application_name}"
    exec_period = (
        f"{meta.assessment_start_date} – {meta.assessment_end_date}"
        if meta.assessment_start_date and meta.assessment_end_date
        else (meta.assessment_end_date or meta.assessment_start_date or meta.report_date)
    )

    for idx_p, p in enumerate(doc.paragraphs[:15]):
        if "Security Testing Report for" in p.text:
            if p.text.strip().endswith("for") and idx_p + 1 < len(doc.paragraphs) and doc.paragraphs[idx_p + 1].text.strip():
                _set_para_text_keep_style(p._element, f"{cat_short} Security Testing Report for")
                _set_para_text_keep_style(doc.paragraphs[idx_p + 1]._element, f"{cust_app} ({meta.testing_methodology})")
            else:
                _set_para_text_keep_style(
                    p._element,
                    f"{cat_short} Security Testing Report for {cust_app} ({meta.testing_methodology})",
                )
            break

    t0 = _find_table_by_header(doc, "Report Release Date")
    if t0 is not None:
        for row in t0.rows:
            label = row.cells[0].text.strip()
            if label == "Report Release Date":
                _set_cell_text(row.cells[1]._tc, meta.report_date or meta.assessment_end_date)
            elif label == "Type of Audit":
                _set_cell_text(row.cells[1]._tc, f"{cust_app} {cat_short} Security Testing")
            elif label == "Type of Audit Report":
                _set_cell_text(row.cells[1]._tc, meta.audit_report_type)
            elif label == "Execution Period":
                _set_cell_text(row.cells[1]._tc, exec_period)

    t1 = _find_table_by_header(doc, "Document Title")
    if t1 is not None:
        for row in t1.rows:
            label = row.cells[0].text.strip()
            if label == "Document Title":
                _set_cell_text(row.cells[1]._tc, f"{cat_short} Security Assessment Report – {cust_app}")
            elif label == "Document ID":
                _set_cell_text(row.cells[1]._tc, (meta.document_id or "").strip())
            elif label == "Document Version":
                _set_cell_text(row.cells[1]._tc, meta.report_version)
            elif label == "Prepared by":
                _set_cell_text(row.cells[1]._tc, meta.prepared_by)
            elif label == "Reviewed by":
                _set_cell_text(row.cells[1]._tc, meta.reviewed_by or "Pending Review")

    t2 = _find_table_by_header(doc, "Document Change History")
    if t2 is not None and len(t2.rows) >= 3:
        last_row = t2.rows[2]
        _set_cell_text(last_row.cells[0]._tc, meta.report_version)
        _set_cell_text(last_row.cells[1]._tc, meta.report_date or meta.assessment_end_date)
        _set_cell_text(last_row.cells[2]._tc, meta.audit_report_type)

    t3 = _find_table_by_header(doc, "Asset Description")
    if t3 is not None and len(t3.rows) >= 2:
        for row in t3.rows:
            for cell in row.cells:
                _remove_cell_nowrap(cell._tc)
        hdrs = [c.text.strip().lower() for c in t3.rows[0].cells]
        r = t3.rows[1]
        for ci, h in enumerate(hdrs):
            if ci >= len(r.cells):
                break
            if h.startswith("s. no") or h.startswith("s.no"):
                _set_cell_text(r.cells[ci]._tc, "1", align="center")
            elif "asset description" in h:
                _set_cell_text(r.cells[ci]._tc, f"{cust_app} {cat_short}", align="left")
            elif "criticality" in h:
                _set_cell_text(
                    r.cells[ci]._tc,
                    meta.asset_criticality,
                    fg_hex="C00000" if meta.asset_criticality.upper() == "HIGH" else None,
                    align="center",
                )
            elif "environment" in h:
                _set_cell_text(r.cells[ci]._tc, meta.testing_environment, align="center")
            elif "url" in h or "endpoint" in h or "apk" in h or "application name" in h:
                _set_cell_text(
                    r.cells[ci]._tc,
                    meta.application_url or meta.application_name,
                    fg_hex="0563C1",
                    align="left",
                )
            elif "other details" in h or "scope" in h:
                _set_cell_text(r.cells[ci]._tc, (meta.scope_notes or "").strip(), align="left")


def _set_para_rich_runs(p_elem, segments: List[tuple[str, Optional[str], bool]]) -> None:
    """Populate paragraph with multiple styled runs [(text, color_hex, bold)] preserving base font/size."""
    runs = p_elem.findall(qn("w:r"))
    base_rpr = None
    if runs:
        rpr = runs[0].find(qn("w:rPr"))
        if rpr is not None:
            base_rpr = deepcopy(rpr)
        for r in runs:
            p_elem.remove(r)
    for h in p_elem.findall(qn("w:hyperlink")):
        p_elem.remove(h)

    for text, color_hex, is_bold in segments:
        r = OxmlElement("w:r")
        if base_rpr is not None:
            rPr = deepcopy(base_rpr)
        else:
            rPr = OxmlElement("w:rPr")
            rFonts = OxmlElement("w:rFonts")
            rFonts.set(qn("w:ascii"), "Times New Roman")
            rFonts.set(qn("w:hAnsi"), "Times New Roman")
            rFonts.set(qn("w:cs"), "Times New Roman")
            rPr.append(rFonts)

        if color_hex:
            for old_c in rPr.findall(qn("w:color")):
                rPr.remove(old_c)
            c_el = OxmlElement("w:color")
            c_el.set(qn("w:val"), color_hex)
            rPr.append(c_el)

        for old_b in rPr.findall(qn("w:b")):
            rPr.remove(old_b)
        for old_bcs in rPr.findall(qn("w:bCs")):
            rPr.remove(old_bcs)
        if is_bold:
            rPr.append(OxmlElement("w:b"))

        r.append(rPr)
        t = OxmlElement("w:t")
        t.text = text
        if text.startswith(" ") or text.endswith(" "):
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        r.append(t)
        p_elem.append(r)


def _make_page_break_p():
    p = OxmlElement("w:p")
    r = OxmlElement("w:r")
    br = OxmlElement("w:br")
    br.set(qn("w:type"), "page")
    r.append(br)
    p.append(r)
    return p


def _ensure_para_page_break_before(p_elem, keep_next: bool = True) -> None:
    pPr = p_elem.find(qn("w:pPr"))
    if pPr is None:
        pPr = OxmlElement("w:pPr")
        p_elem.insert(0, pPr)
    if pPr.find(qn("w:pageBreakBefore")) is None:
        pPr.append(OxmlElement("w:pageBreakBefore"))
    if keep_next and pPr.find(qn("w:keepNext")) is None:
        pPr.append(OxmlElement("w:keepNext"))


def _ensure_row_cant_split(tr_elem, keep_next: bool = False) -> None:
    trPr = tr_elem.find(qn("w:trPr"))
    if trPr is None:
        trPr = OxmlElement("w:trPr")
        tr_elem.insert(0, trPr)
    if trPr.find(qn("w:cantSplit")) is None:
        trPr.append(OxmlElement("w:cantSplit"))
    if keep_next:
        for tc in tr_elem.findall(qn("w:tc")):
            for p in tc.findall(qn("w:p")):
                pPr = p.find(qn("w:pPr"))
                if pPr is None:
                    pPr = OxmlElement("w:pPr")
                    p.insert(0, pPr)
                if pPr.find(qn("w:keepNext")) is None:
                    pPr.append(OxmlElement("w:keepNext"))


def _update_owasp_table(
    doc: Document,
    owasp_summary: List[OwaspCategorySummary],
    findings: Optional[List[FindingItem]] = None,
) -> None:
    t_owasp = _find_table_by_header(doc, "Application Status") or _find_table_by_header(doc, "Web Service Status")
    if t_owasp is None:
        return

    if owasp_summary and len(t_owasp.rows[0].cells) >= 3:
        std_title = f"{owasp_summary[0].standard} {owasp_summary[0].edition}".strip()
        _set_cell_text(t_owasp.rows[0].cells[1]._tc, std_title, fg_hex="FFFFFF", bold=True)

    # Build direct lookup of OWASP categories found in the findings summary table
    unsafe_codes: set[str] = set()
    unsafe_names: set[str] = set()
    for f in (findings or []):
        for m in f.owasp_mappings:
            clean_m_name = re.sub(r"\s*\(Unconfirmed.*?\)$", "", m.name or "").strip().lower()
            if not (m.name or "").endswith("(Unconfirmed – Manual Review)"):
                if m.code:
                    unsafe_codes.add(m.code.strip().lower())
                if clean_m_name:
                    unsafe_names.add(clean_m_name)
        if " - " in (f.title or ""):
            prefix = f.title.split(" - ", 1)[0].strip().lower()
            if prefix:
                unsafe_names.add(prefix)

    template_row_xml = deepcopy(t_owasp.rows[1]._tr) if len(t_owasp.rows) > 1 else None
    while len(t_owasp.rows) > 1:
        t_owasp._tbl.remove(t_owasp.rows[-1]._tr)

    for item in owasp_summary:
        if template_row_xml is None:
            continue
        new_tr = deepcopy(template_row_xml)
        t_owasp._tbl.append(new_tr)
        _ensure_row_cant_split(new_tr)
        tcs = new_tr.findall(qn("w:tc"))
        if len(tcs) >= 3:
            _set_cell_margins(tcs[0], top=60, bottom=60, left=90, right=90)
            _set_cell_margins(tcs[1], top=60, bottom=60, left=100, right=100)
            _set_cell_margins(tcs[2], top=60, bottom=60, left=90, right=90)
            _set_cell_text(tcs[0], str(item.number), align="center", clean_style=True)
            # Show only the OWASP category name (no A01:2025 code prefix)
            _set_cell_text(tcs[1], item.name, align="left", clean_style=True)
            is_found = (
                bool(item.mapped_finding_ids)
                or item.status.startswith("Unsafe")
                or item.code.strip().lower() in unsafe_codes
                or item.name.strip().lower() in unsafe_names
            )
            status_short = "Unsafe" if is_found else "Safe"
            fg = "C00000" if status_short == "Unsafe" else "000000"
            _set_cell_text(tcs[2], status_short, fg_hex=fg, bold=(status_short == "Unsafe"), align="center", clean_style=True)

    _normalize_table_layout(t_owasp._tbl, [900, 9600, 3500], tbl_ind=0, header_repeat=True)


def _update_executive_summary_table(
    doc: Document,
    findings: List[FindingItem],
    stats: SeverityStats,
    allocator: BookmarkIdAllocator,
) -> None:
    for p in doc.paragraphs:
        if p.text.strip().lower() in ("executive summary", "summary of findings"):
            _add_internal_bookmark_to_paragraph(p._element, "vapt_exec_summary", allocator)
            break

    t_exec = _find_table_by_header(doc, "Observation/ Vulnerability title")
    if t_exec is None or len(t_exec.rows) < 2:
        return

    # Balanced fixed column widths matching Web BlackBox style (sum = 14400 dxa)
    exec_col_widths = [750, 2600, 2250, 1450, 1350, 3600, 2400]

    # Clean header row wrapping & margins
    for c_idx, cell in enumerate(t_exec.rows[0].cells):
        _remove_cell_nowrap(cell._tc)
        _set_cell_margins(cell._tc, top=80, bottom=80, left=90, right=90)
        _set_cell_valign(cell._tc, "center")

    row_template = deepcopy(t_exec.rows[1]._tr)
    while len(t_exec.rows) > 1:
        t_exec._tbl.remove(t_exec.rows[-1]._tr)

    for f in findings:
        new_tr = deepcopy(row_template)
        t_exec._tbl.append(new_tr)
        _ensure_row_cant_split(new_tr)
        tcs = new_tr.findall(qn("w:tc"))
        if len(tcs) < 7:
            continue

        for tc in tcs:
            _remove_cell_nowrap(tc)
            _set_cell_margins(tc, top=80, bottom=80, left=90, right=90)
            _set_cell_valign(tc, "center")
            # Clear template sample cell background shading except severity cell
            tcPr = tc.find(qn("w:tcPr"))
            if tcPr is not None:
                for old_shd in tcPr.findall(qn("w:shd")):
                    tcPr.remove(old_shd)

        # Col 0: Clickable internal hyperlink -> Detailed Observation S.No bookmark
        _set_cell_internal_hyperlink(tcs[0], str(f.serial_number), f.bookmark_name, font_sz="20")
        _set_cell_text(
            tcs[1],
            f.affected_asset or "Target Application",
            fg_hex="0563C1",
            align="left",
            font_sz="20",
            clean_style=True,
        )
        _set_cell_text(tcs[2], f.title, fg_hex="000000", align="left", font_sz="20", clean_style=True)
        _set_cell_text(tcs[3], f.cve_cwe or "N/A", fg_hex="000000", align="center", font_sz="20", clean_style=True)

        sev_label = f.severity or "Unclassified"
        sev_style = SEVERITY_COLORS.get(sev_label, {"bg": "D9D9D9", "fg": "000000"})
        _set_cell_text(
            tcs[4],
            sev_label,
            bg_hex=sev_style["bg"],
            fg_hex=sev_style["fg"],
            bold=True,
            align="center",
            font_sz="20",
            clean_style=True,
        )

        _set_cell_text(tcs[5], f.recommendation, fg_hex="000000", align="left", font_sz="20", clean_style=True)
        _set_cell_text(
            tcs[6],
            f.references[0] if f.references else "Refer Detailed Observation",
            fg_hex="0563C1" if f.references else "000000",
            align="left",
            font_sz="20",
            clean_style=True,
        )

    _normalize_table_layout(t_exec._tbl, exec_col_widths, tbl_ind=0, header_repeat=True)


def _is_detailed_observation_table(tbl) -> bool:
    if len(tbl.columns) != 2 or len(tbl.rows) < 8:
        return False
    col0_text = " ".join(r.cells[0].text.strip().lower() for r in tbl.rows[:4])
    return "observation / vulnerability title" in col0_text or "detailed observation" in col0_text


def _ensure_sno_row_in_master_table(master_tbl_xml) -> None:
    """Prepend an S.No row above Affected Asset when the template lacks one (matches Web BlackBox style)."""
    trs = master_tbl_xml.findall(qn("w:tr"))
    if not trs:
        return
    first_tcs = trs[0].findall(qn("w:tc"))
    if first_tcs:
        first_lbl = _para_text(first_tcs[0]).strip().lower()
        if first_lbl.startswith("s.no") or first_lbl.startswith("sr.no"):
            return

    sno_tr = deepcopy(trs[0])
    # Clear any bookmarks from cloned row
    for b in list(sno_tr.xpath('.//*[local-name()="bookmarkStart"] | .//*[local-name()="bookmarkEnd"]')):
        parent = b.getparent()
        if parent is not None:
            parent.remove(b)

    sno_tcs = sno_tr.findall(qn("w:tc"))
    if len(sno_tcs) >= 2:
        _set_cell_text(sno_tcs[0], "S.No", bold=True, align="left", font_sz="22", clean_style=False)
        _set_cell_text(sno_tcs[1], "1", fg_hex="000000", bold=True, align="left", font_sz="22", clean_style=True)

    trs[0].addprevious(sno_tr)


def _rebuild_detailed_observations(
    doc: Document,
    findings: List[FindingItem],
    allocator: BookmarkIdAllocator,
) -> None:
    """
    Preserve the template's Detailed Observation table structure, ensure an S.No row exists at top
    (matching Web BlackBox style), remove sample tables, and emit 1..N synchronized tables with
    bookmarks, one-vulnerability-per-page isolation, lossless POC screenshots, and conditional captions.
    """
    obs_tables = [t for t in doc.tables if _is_detailed_observation_table(t)]
    if not obs_tables:
        return

    master_tbl_xml = deepcopy(obs_tables[0]._tbl)
    _ensure_sno_row_in_master_table(master_tbl_xml)
    _normalize_table_layout(master_tbl_xml, [3300, 10700], tbl_ind=200, header_repeat=False)

    body = doc._element.body
    detailed_heading = None
    conclusion_heading = None
    for child in body:
        if child.tag.endswith("}p"):
            txt = _para_text(child).strip().lower()
            if txt == "detailed observations":
                detailed_heading = child
            elif txt == "overall conclusion":
                conclusion_heading = child

    if detailed_heading is not None and conclusion_heading is not None:
        children = list(body)
        start_idx = children.index(detailed_heading) + 1
        end_idx = children.index(conclusion_heading)
        for el in children[start_idx:end_idx]:
            body.remove(el)
    else:
        for ot in obs_tables:
            body.remove(ot._tbl)

    if detailed_heading is not None:
        children_now = list(body)
        dh_idx = children_now.index(detailed_heading)
        has_recent_pb = False
        for back in range(max(0, dh_idx - 3), dh_idx):
            el = children_now[back]
            if el.xpath('.//*[local-name()="br" and @*[local-name()="type"]="page"]'):
                has_recent_pb = True
                break
            if el.tag.endswith("}p") and not _para_text(el).strip() and not el.xpath('.//*[local-name()="drawing"]'):
                body.remove(el)
        if not has_recent_pb:
            detailed_heading.addprevious(_make_page_break_p())
        h_pPr = detailed_heading.find(qn("w:pPr"))
        if h_pPr is None:
            h_pPr = OxmlElement("w:pPr")
            detailed_heading.insert(0, h_pPr)
        if h_pPr.find(qn("w:keepNext")) is None:
            h_pPr.append(OxmlElement("w:keepNext"))

    insert_before_el = conclusion_heading
    desc_cache_sep = "\n\n"
    for idx, f in enumerate(findings):
        if idx > 0:
            pb = _make_page_break_p()
            if insert_before_el is not None:
                insert_before_el.addprevious(pb)
            else:
                body.append(pb)

        new_tbl_el = deepcopy(master_tbl_xml)
        if insert_before_el is not None:
            insert_before_el.addprevious(new_tbl_el)
        else:
            body.append(new_tbl_el)

        trs = new_tbl_el.findall(qn("w:tr"))
        if len(trs) < 8:
            continue

        for r_i, tr in enumerate(trs):
            _ensure_row_cant_split(tr, keep_next=(r_i < 3))

        desc_part = (f.description or "").strip()
        obs_part = (f.observation or "").strip()
        if desc_part and obs_part and obs_part.lower() != desc_part.lower():
            obs_body = f"{desc_part}{desc_cache_sep}{obs_part}"
        else:
            obs_body = obs_part or desc_part

        sev_label = f.severity or "Unclassified"
        sev_style = SEVERITY_COLORS.get(sev_label, {"bg": "D9D9D9", "fg": "000000"})
        refs_text = "\n".join(f.references) if f.references else "https://owasp.org/"

        bookmark_attached = False
        evidence_row_idx: Optional[int] = None
        for r_i, tr in enumerate(trs):
            r_tcs = tr.findall(qn("w:tc"))
            if len(r_tcs) < 2:
                continue
            _remove_cell_nowrap(r_tcs[0])
            _remove_cell_nowrap(r_tcs[1])
            _set_cell_margins(r_tcs[0], top=80, bottom=80, left=100, right=100)
            _set_cell_margins(r_tcs[1], top=80, bottom=80, left=100, right=100)
            lbl = _para_text(r_tcs[0]).strip().lower()
            val_tc = r_tcs[1]

            if lbl.startswith("s.no") or lbl.startswith("sr.no"):
                _set_cell_text(val_tc, str(f.serial_number), fg_hex="000000", bold=True, align="left", font_sz="22", clean_style=True)
                p_el = val_tc.find(qn("w:p"))
                if p_el is not None and not bookmark_attached:
                    _add_internal_bookmark_to_paragraph(p_el, f.bookmark_name, allocator)
                    bookmark_attached = True
            elif "affected asset" in lbl:
                _set_cell_text(val_tc, f.affected_asset or "Target Application", fg_hex="0563C1", align="left", font_sz="22", clean_style=True)
                if not bookmark_attached and r_i == 0:
                    p_el = val_tc.find(qn("w:p"))
                    if p_el is not None:
                        _add_internal_bookmark_to_paragraph(p_el, f.bookmark_name, allocator)
                        bookmark_attached = True
            elif "observation / vulnerability title" in lbl or "vulnerability title" in lbl:
                _set_cell_text(val_tc, f.title, fg_hex="000000", bold=True, align="left", font_sz="22", clean_style=True)
                if not bookmark_attached:
                    p_el = val_tc.find(qn("w:p"))
                    if p_el is not None:
                        _add_internal_bookmark_to_paragraph(p_el, f.bookmark_name, allocator)
                        bookmark_attached = True
            elif "detailed observation" in lbl:
                _set_cell_text(val_tc, obs_body, fg_hex="000000", align="left", font_sz="22", clean_style=True)
            elif "security impact" in lbl:
                _set_cell_text(val_tc, f.impact, fg_hex="000000", align="left", font_sz="22", clean_style=True)
            elif "cve" in lbl or "cwe" in lbl:
                _set_cell_text(val_tc, f.cve_cwe or "CWE-Pending", fg_hex="000000", align="left", font_sz="22", clean_style=True)
            elif "severity" in lbl:
                _set_cell_text(val_tc, sev_label, bg_hex=sev_style["bg"], fg_hex=sev_style["fg"], bold=True, align="left", font_sz="22", clean_style=True)
            elif "recommendation" in lbl:
                _set_cell_text(val_tc, f.recommendation, fg_hex="000000", align="left", font_sz="22", clean_style=True)
            elif "new or repeat" in lbl:
                _set_cell_text(val_tc, f.new_or_repeat or "New", fg_hex="000000", align="left", font_sz="22", clean_style=True)
            elif "evidence" in lbl or "proof of concept" in lbl:
                evidence_row_idx = r_i
            elif "reference" in lbl:
                _set_cell_text(val_tc, refs_text, fg_hex="0563C1", align="left", font_sz="22", clean_style=True)

        # Evidence / POC screenshots + conditional figure descriptions
        if evidence_row_idx is not None:
            ev_cell = trs[evidence_row_idx].findall(qn("w:tc"))[1]
            existing_ps = ev_cell.findall(qn("w:p"))
            caption_p_template = deepcopy(existing_ps[1]) if len(existing_ps) > 1 else None
            for p in existing_ps:
                ev_cell.remove(p)

            if not f.screenshots:
                no_ev_p = OxmlElement("w:p")
                ev_cell.append(no_ev_p)
                _set_para_text_keep_style(
                    no_ev_p,
                    "No POC screenshot supplied — requires assessor verification.",
                    color_hex="000000",
                    font_sz="22",
                    clean_inherit=True,
                )
            else:
                from docx.table import Table as DocxTable
                docx_tbl = DocxTable(new_tbl_el, doc)
                cell_obj = docx_tbl.rows[evidence_row_idx].cells[1]
                for shot in f.screenshots:
                    img_bytes = base64.b64decode(shot.data_base64)
                    w_in = 4.6
                    try:
                        with Image.open(io.BytesIO(img_bytes)) as im:
                            px_w, px_h = im.size
                            if px_w > 0 and px_h > 0:
                                ratio = px_h / px_w
                                if w_in * ratio > 4.2:
                                    w_in = max(2.0, 4.2 / ratio)
                    except Exception:
                        pass

                    img_p = cell_obj.add_paragraph()
                    img_p.alignment = 1
                    run = img_p.add_run()
                    run.add_picture(io.BytesIO(img_bytes), width=Inches(w_in))

                    # Only render a figure description if one was provided in the POC doc or entered by the user
                    cap_text = (shot.caption or "").strip()
                    if cap_text:
                        if caption_p_template is not None:
                            cap_p = deepcopy(caption_p_template)
                            ev_cell.append(cap_p)
                            _normalize_cell_paragraph(cap_p, align="center", font_sz="20")
                            _set_para_text_keep_style(cap_p, cap_text, color_hex="000000", font_sz="20", clean_inherit=True)
                        else:
                            cap_p_obj = cell_obj.add_paragraph()
                            cap_p_obj.alignment = 1
                            _set_para_text_keep_style(cap_p_obj._element, cap_text, color_hex="000000", font_sz="20", clean_inherit=True)

        if idx == len(findings) - 1 and insert_before_el is not None:
            insert_before_el.addprevious(_make_page_break_p())


def _normalize_page_alignment(doc: Document) -> None:
    """Clean empty headings and redundant spacer paragraphs, and ensure major sections align on clean pages."""
    body = doc._element.body
    children = list(body)

    # Remove empty Heading1 paragraphs (present in Web_GreyBox)
    for el in children:
        if el.tag.endswith("}p") and not _para_text(el).strip():
            pPr = el.find(qn("w:pPr"))
            pStyle = pPr.find(qn("w:pStyle")) if pPr is not None else None
            has_sect = pPr is not None and pPr.find(qn("w:sectPr")) is not None
            has_pb = bool(el.xpath('.//*[local-name()="br" and @*[local-name()="type"]="page"]'))
            has_drawing = bool(el.xpath('.//*[local-name()="drawing"]'))
            if pStyle is not None and pStyle.get(qn("w:val"), "").startswith("Heading") and not has_sect and not has_pb and not has_drawing:
                body.remove(el)

    section_headings = {
        "owasp top 10 vulnerabilities vs application state",
        "owasp top 10 api security risks vs api state",
        "graphical representation",
        "graphical representation of issues identified",
        "executive summary",
        "summary of findings",
    }

    children = list(body)
    for idx, el in enumerate(children):
        if not el.tag.endswith("}p"):
            continue
        txt = _para_text(el).strip().lower()
        if txt not in section_headings:
            continue

        # Collapse runs of redundant empty spacer paragraphs immediately preceding this heading
        j = idx - 1
        while j >= 0:
            prev = children[j]
            if not prev.tag.endswith("}p") or _para_text(prev).strip():
                break
            pPr = prev.find(qn("w:pPr"))
            has_sect = pPr is not None and pPr.find(qn("w:sectPr")) is not None
            has_pb = bool(prev.xpath('.//*[local-name()="br" and @*[local-name()="type"]="page"]'))
            has_drawing = bool(prev.xpath('.//*[local-name()="drawing"]'))
            if has_sect or has_pb or has_drawing:
                break
            body.remove(prev)
            j -= 1

        # Determine if immediately preceded by a section break (which already starts a new page)
        preceded_by_sect = False
        cur_children = list(body)
        cur_idx = cur_children.index(el)
        if cur_idx > 0 and cur_children[cur_idx - 1].tag.endswith("}p"):
            prev_pPr = cur_children[cur_idx - 1].find(qn("w:pPr"))
            if prev_pPr is not None and prev_pPr.find(qn("w:sectPr")) is not None:
                preceded_by_sect = True

        if not preceded_by_sect:
            _ensure_para_page_break_before(el, keep_next=True)


def _update_overall_conclusion(
    doc: Document,
    meta: ReportMetadataInput,
    findings: List[FindingItem],
    stats: SeverityStats,
) -> None:
    cust_app = f"{meta.customer_name}-{meta.application_name}"
    cat_short = (
        "Web Application"
        if meta.assessment_category.startswith("Web")
        else "Mobile Application"
        if meta.assessment_category.startswith("Mobile")
        else "API"
    )
    end_date = meta.assessment_end_date or meta.report_date

    in_conclusion = False
    bullet_paras = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t.lower() == "overall conclusion":
            in_conclusion = True
            continue
        if not in_conclusion:
            continue

        tl = t.lower()
        if "had found" in tl or ("security testing" in tl and "has been done" in tl):
            sev_pairs = [
                ("Critical", stats.Critical, "C00000"),
                ("High", stats.High, "FF0000"),
                ("Medium", stats.Medium, "FFC000"),
                ("Low", stats.Low, "00B0F0"),
                ("Info", stats.Informational, "7030A0"),
            ]
            found = [(label, cnt, col) for label, cnt, col in sev_pairs if cnt > 0]
            segments: List[tuple[str, Optional[str], bool]] = [
                (f"{cust_app} {cat_short}", None, True),
                (" security testing assessment has been done on ", None, False),
                (f"{end_date}", None, True),
                (" and during this process the Security Testing Team had found ", None, False),
            ]
            if found:
                for idx_s, (label, cnt, col) in enumerate(found):
                    if idx_s > 0:
                        sep = " and " if idx_s == len(found) - 1 else ", "
                        segments.append((sep, None, False))
                    segments.append((f"{cnt:02d} {label}", col, True))
                segments.append((" severity vulnerabilities among the total ", None, False))
            else:
                segments.append(("00 ", None, True))
                segments.append(("vulnerabilities among the total ", None, False))
            segments.append((f"{stats.total:02d}", None, True))
            segments.append((" vulnerabilities.", None, False))
            _set_para_rich_runs(p._element, segments)
        elif "overall risk identified in this assessment" in tl:
            risk_color = SEVERITY_COLORS.get(stats.overall_risk, {}).get("bg", "FFC000")
            _set_para_rich_runs(
                p._element,
                [
                    ("The overall risk identified in this assessment because of the penetration test is ", None, False),
                    (f'"{stats.overall_risk}"', risk_color, True),
                    (" based on the findings observed on the application.", None, False),
                ],
            )
        elif (p.style and p.style.name == "List Paragraph") or p._element.find(f".//{qn('w:numPr')}") is not None:
            bullet_paras.append(p)
        elif "current security posture" in tl:
            _set_para_text_keep_style(
                p._element,
                f"As a result of the assessment, we recommend {cust_app} implement the remediation actions "
                f"documented against all identified findings, prioritizing Critical and High risk issues first, "
                f"followed by Medium, Low, and Informational observations, and conduct a reassessment for closure verification.",
            )

    top_recs = []
    seen_recs = set()
    for f in findings:
        rec = (f.recommendation or "").strip()
        if rec and rec not in seen_recs:
            seen_recs.add(rec)
            top_recs.append(rec)
        if len(top_recs) >= 5:
            break

    if bullet_paras:
        while len(bullet_paras) < len(top_recs):
            cloned = deepcopy(bullet_paras[-1]._element)
            bullet_paras[-1]._element.addnext(cloned)
            from docx.text.paragraph import Paragraph
            bullet_paras.append(Paragraph(cloned, doc))

        for idx, bp in enumerate(bullet_paras):
            if idx < len(top_recs):
                _set_para_text_keep_style(bp._element, top_recs[idx])
            else:
                parent = bp._element.getparent()
                if parent is not None:
                    parent.remove(bp._element)


def _configure_chart_dlbls(dlbls_el) -> None:
    """Reset stale per-slice <c:dLbl> overrides and display category name, vulnerability count, and percent."""
    if dlbls_el is None:
        return
    for d in list(dlbls_el.findall(f"{{{C_NS}}}dLbl")):
        dlbls_el.remove(d)
    for tag_name in (
        "dLblPos",
        "showLegendKey",
        "showVal",
        "showCatName",
        "showSerName",
        "showPercent",
        "showBubbleSize",
        "showLeaderLines",
        "separator",
    ):
        for el in list(dlbls_el.findall(f"{{{C_NS}}}{tag_name}")):
            dlbls_el.remove(el)

    pos = etree.Element(f"{{{C_NS}}}dLblPos", val="bestFit")
    show_lk = etree.Element(f"{{{C_NS}}}showLegendKey", val="0")
    show_val = etree.Element(f"{{{C_NS}}}showVal", val="1")
    show_cat = etree.Element(f"{{{C_NS}}}showCatName", val="1")
    show_ser = etree.Element(f"{{{C_NS}}}showSerName", val="0")
    show_pct = etree.Element(f"{{{C_NS}}}showPercent", val="1")
    show_bub = etree.Element(f"{{{C_NS}}}showBubbleSize", val="0")
    sep = etree.Element(f"{{{C_NS}}}separator")
    sep.text = ", "
    show_ll = etree.Element(f"{{{C_NS}}}showLeaderLines", val="1")

    # Insert before extLst if present so OOXML schema ordering stays valid
    ext_lst = dlbls_el.find(f"{{{C_NS}}}extLst")
    leader_lines = dlbls_el.find(f"{{{C_NS}}}leaderLines")
    anchor = leader_lines if leader_lines is not None else ext_lst
    new_nodes = [pos, show_lk, show_val, show_cat, show_ser, show_pct, show_bub, sep, show_ll]
    if anchor is not None:
        anchor_idx = list(dlbls_el).index(anchor)
        for offset, node in enumerate(new_nodes):
            dlbls_el.insert(anchor_idx + offset, node)
    else:
        for node in new_nodes:
            dlbls_el.append(node)


def _update_native_pie_chart_in_zip(docx_bytes: bytes, stats: SeverityStats) -> bytes:
    """
    Update word/charts/chart*.xml and word/embeddings/*.xlsx so the native 3D Pie Chart
    in Graphical Representation displays exact vulnerability counts, labels, percentages, and colors.
    """
    categories = [
        ("Critical", stats.Critical, "C00000"),
        ("High", stats.High, "FF0000"),
        ("Medium", stats.Medium, "FFC000"),
        ("Low", stats.Low, "00B0F0"),
        ("Informational", stats.Informational, "7030A0"),
    ]
    active = [(name, cnt, col) for name, cnt, col in categories if cnt > 0]
    if not active:
        active = [("No Findings", 1, "94A3B8")]

    in_buf = io.BytesIO(docx_bytes)
    parser = safe_xml_parser()

    # Determine sheet name from embedded workbook if present
    sheet_name = "Sheet1"
    with zipfile.ZipFile(in_buf, "r") as zprobe:
        for fname in zprobe.namelist():
            if fname.startswith("word/embeddings/") and fname.endswith(".xlsx"):
                try:
                    wb_probe = openpyxl.load_workbook(io.BytesIO(zprobe.read(fname)))
                    if wb_probe.sheetnames:
                        sheet_name = wb_probe.sheetnames[0]
                    break
                except Exception:
                    pass

    in_buf.seek(0)
    out_buf = io.BytesIO()
    last_row = 1 + len(active)

    with zipfile.ZipFile(in_buf, "r") as zin, zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("word/charts/chart") and item.filename.endswith(".xml"):
                root = etree.fromstring(data, parser=parser)
                for plot in (root.findall(f".//{{{C_NS}}}pie3DChart") + root.findall(f".//{{{C_NS}}}pieChart")):
                    _configure_chart_dlbls(plot.find(f"{{{C_NS}}}dLbls"))

                ser = root.find(f".//{{{C_NS}}}ser")
                if ser is not None:
                    for dpt in ser.findall(f"{{{C_NS}}}dPt"):
                        ser.remove(dpt)

                    ser_dlbls = ser.find(f"{{{C_NS}}}dLbls")
                    if ser_dlbls is None:
                        ser_dlbls = etree.Element(f"{{{C_NS}}}dLbls")
                        cat_el_tmp = ser.find(f"{{{C_NS}}}cat")
                        if cat_el_tmp is not None:
                            ser.insert(list(ser).index(cat_el_tmp), ser_dlbls)
                        else:
                            ser.append(ser_dlbls)
                    _configure_chart_dlbls(ser_dlbls)

                    cat_el = ser.find(f"{{{C_NS}}}cat")
                    val_el = ser.find(f"{{{C_NS}}}val")

                    insert_anchor = ser_dlbls if ser_dlbls is not None else cat_el
                    insert_idx = list(ser).index(insert_anchor) if insert_anchor is not None else len(list(ser))
                    for pt_idx, (_, _, hex_col) in enumerate(active):
                        dpt = etree.Element(f"{{{C_NS}}}dPt")
                        etree.SubElement(dpt, f"{{{C_NS}}}idx", val=str(pt_idx))
                        spPr = etree.SubElement(dpt, f"{{{C_NS}}}spPr")
                        solidFill = etree.SubElement(spPr, f"{{{A_NS}}}solidFill")
                        etree.SubElement(solidFill, f"{{{A_NS}}}srgbClr", val=hex_col)
                        ser.insert(insert_idx + pt_idx, dpt)

                    if cat_el is not None:
                        cat_f = cat_el.find(f".//{{{C_NS}}}f")
                        if cat_f is not None:
                            cat_f.text = f"{sheet_name}!$A$2:$A${last_row}"
                        str_cache = cat_el.find(f".//{{{C_NS}}}strCache")
                        if str_cache is not None:
                            for child in list(str_cache):
                                str_cache.remove(child)
                            etree.SubElement(str_cache, f"{{{C_NS}}}ptCount", val=str(len(active)))
                            for pt_idx, (name, _, _) in enumerate(active):
                                pt = etree.SubElement(str_cache, f"{{{C_NS}}}pt", idx=str(pt_idx))
                                v = etree.SubElement(pt, f"{{{C_NS}}}v")
                                v.text = name

                    if val_el is not None:
                        val_f = val_el.find(f".//{{{C_NS}}}f")
                        if val_f is not None:
                            val_f.text = f"{sheet_name}!$B$2:$B${last_row}"
                        num_cache = val_el.find(f".//{{{C_NS}}}numCache")
                        if num_cache is not None:
                            for child in list(num_cache):
                                if child.tag != f"{{{C_NS}}}formatCode":
                                    num_cache.remove(child)
                            etree.SubElement(num_cache, f"{{{C_NS}}}ptCount", val=str(len(active)))
                            for pt_idx, (_, cnt, _) in enumerate(active):
                                pt = etree.SubElement(num_cache, f"{{{C_NS}}}pt", idx=str(pt_idx))
                                v = etree.SubElement(pt, f"{{{C_NS}}}v")
                                v.text = str(cnt)

                data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone="yes")

            elif item.filename.startswith("word/embeddings/") and item.filename.endswith(".xlsx"):
                try:
                    wb = openpyxl.load_workbook(io.BytesIO(data))
                    ws = wb.active
                    for r_i in range(2, 25):
                        ws.cell(row=r_i, column=1, value=None)
                        ws.cell(row=r_i, column=2, value=None)
                    ws.cell(row=1, column=1, value="Severity")
                    ws.cell(row=1, column=2, value="Count")
                    for idx, (name, cnt, _) in enumerate(active, start=2):
                        ws.cell(row=idx, column=1, value=name)
                        ws.cell(row=idx, column=2, value=cnt)
                    xbuf = io.BytesIO()
                    wb.save(xbuf)
                    data = xbuf.getvalue()
                except Exception:
                    pass

            zout.writestr(item, data)

    return out_buf.getvalue()


def generate_vapt_docx_report(
    template_path: Path,
    output_path: Path,
    meta: ReportMetadataInput,
    findings: List[FindingItem],
    owasp_summary: List[OwaspCategorySummary],
    report_code: str,
) -> Dict[str, Any]:
    """
    Generate the final customer-ready VAPT DOCX report directly from the selected template
    while normalizing wrapping, S.No rows, hyperlinks, OWASP status, charts, and pagination.
    """
    doc = Document(str(template_path))
    stats = compute_severity_stats(findings)
    allocator = BookmarkIdAllocator(start=500)
    cust_app = f"{meta.customer_name}-{meta.application_name}"

    _replace_global_placeholders(doc, cust_app, meta.customer_name, meta.application_name)
    _update_cover_and_control_tables(doc, meta, report_code)
    _update_owasp_table(doc, owasp_summary, findings)
    _update_executive_summary_table(doc, findings, stats, allocator)
    _rebuild_detailed_observations(doc, findings, allocator)
    _update_overall_conclusion(doc, meta, findings, stats)
    _normalize_page_alignment(doc)

    raw_buf = io.BytesIO()
    doc.save(raw_buf)

    final_bytes = _update_native_pie_chart_in_zip(raw_buf.getvalue(), stats)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(final_bytes)

    return {
        "output_path": str(output_path),
        "size_bytes": len(final_bytes),
        "severity_stats": stats.model_dump(),
    }
