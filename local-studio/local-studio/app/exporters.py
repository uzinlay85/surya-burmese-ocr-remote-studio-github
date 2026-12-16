"""Exporters for Surya Burmese OCR Studio: DOCX (Pyidaungsu), EPUB 3, HTML, Markdown, Plain Text."""

from __future__ import annotations

import html
import io
import re
from pathlib import Path
from typing import Dict, List
import zipfile
from bs4 import BeautifulSoup

from .myanmar_tools import normalize_myanmar_unicode

_XML_BAD_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_INLINE_FMT_RE = re.compile(r'(<b>.*?</b>|<i>.*?</i>)', re.DOTALL | re.IGNORECASE)


def _xml_clean(s: str) -> str:
    return normalize_myanmar_unicode(_XML_BAD_RE.sub('', s or ''))


def _active_blocks(page: dict, skip_scanned_hf: bool = True) -> List[dict]:
    if page.get("mode") == "skip":
        return []
    out = []
    for b in page.get("blocks", []):
        if b.get("excluded"):
            continue
        if skip_scanned_hf and b.get("kind") in ("Page Header", "Page Footer"):
            continue
        out.append(b)
    return out


def _render_inline_html(b: dict) -> str:
    """Return safe HTML text preserving <b> and <i> inline tags when present in b['html']."""
    raw_html = b.get("html") or ""
    txt = b.get("text") or ""
    if "<b>" in raw_html.lower() or "<i>" in raw_html.lower():
        # Strip everything except <b>, </b>, <i>, </i>, <br>
        soup = BeautifulSoup(raw_html, "html.parser")
        parts: List[str] = []
        for node in soup.descendants:
            if isinstance(node, str):
                parent_tags = [p.name.lower() for p in node.parents if p.name]
                escaped = html.escape(normalize_myanmar_unicode(str(node)))
                if "b" in parent_tags or "strong" in parent_tags:
                    escaped = f"<b>{escaped}</b>"
                if "i" in parent_tags or "em" in parent_tags:
                    escaped = f"<i>{escaped}</i>"
                parts.append(escaped)
        joined = "".join(parts).strip()
        if joined:
            return joined.replace("\n", "<br/>")
    return html.escape(_xml_clean(txt.strip())).replace("\n", "<br/>")


def _add_formatted_docx_paragraph(doc, text: str, raw_html: str = "", force_bold: bool = False, force_italic: bool = False) -> None:
    from docx.shared import Pt
    para = doc.add_paragraph()
    # Check if raw_html has inline <b> or <i>
    source = ""
    if ("<b>" in raw_html.lower() or "<i>" in raw_html.lower()) and "<table" not in raw_html.lower():
        soup = BeautifulSoup(raw_html, "html.parser")
        # Build tagged string with only <b>/<i>
        buf: List[str] = []
        for el in soup.descendants:
            if isinstance(el, str):
                tags = {p.name.lower() for p in el.parents if p.name}
                s = _xml_clean(str(el))
                if not s:
                    continue
                if "b" in tags or "strong" in tags:
                    buf.append(f"<b>{s}</b>")
                elif "i" in tags or "em" in tags:
                    buf.append(f"<i>{s}</i>")
                else:
                    buf.append(s)
        source = "".join(buf).strip()

    if not source:
        run = para.add_run(_xml_clean(text))
        run.font.name = "Pyidaungsu"
        run.font.size = Pt(12)
        if force_bold:
            run.bold = True
        if force_italic:
            run.italic = True
        return

    for token in _INLINE_FMT_RE.split(source):
        if not token:
            continue
        low = token.lower()
        if low.startswith("<b>") and low.endswith("</b>"):
            r = para.add_run(token[3:-4])
            r.bold = True
        elif low.startswith("<i>") and low.endswith("</i>"):
            r = para.add_run(token[3:-4])
            r.italic = True
        else:
            r = para.add_run(token)
        r.font.name = "Pyidaungsu"
        r.font.size = Pt(12)
        if force_bold:
            r.bold = True
        if force_italic:
            r.italic = True


def export_text(book: dict) -> str:
    parts: List[str] = []
    for p in book.get("pages", []):
        if p.get("mode") == "skip":
            continue
        blocks = _active_blocks(p)
        if not blocks:
            continue
        lines = [b.get("text", "").strip() for b in blocks if b.get("text", "").strip()]
        if lines:
            parts.append("\n\n".join(lines))
    return "\n\n".join(parts)


def export_markdown(book: dict) -> str:
    parts: List[str] = [f"# {book.get('title', 'OCR Book')}"]
    for p in book.get("pages", []):
        if p.get("mode") == "skip":
            continue
        blocks = _active_blocks(p)
        if not blocks:
            continue
        page_lines: List[str] = []
        for b in blocks:
            txt = b.get("text", "").strip()
            if not txt:
                continue
            kind = b.get("kind", "Paragraph")
            if kind == "Chapter":
                page_lines.append(f"# {txt}")
            elif kind == "Heading":
                page_lines.append(f"## {txt}")
            elif kind == "Section":
                page_lines.append(f"### {txt}")
            elif kind == "Bold text":
                page_lines.append(f"**{txt}**")
            elif kind == "Italic text":
                page_lines.append(f"*{txt}*")
            else:
                page_lines.append(txt)
        if page_lines:
            parts.append("\n\n".join(page_lines))
    return "\n\n".join(parts) + "\n"


def export_html(book: dict) -> str:
    title = html.escape(_xml_clean(book.get("title", "OCR Book")))
    body_parts: List[str] = []
    for p in book.get("pages", []):
        if p.get("mode") == "skip":
            continue
        blocks = _active_blocks(p)
        if not blocks:
            continue
        sec = [f'<section class="page" data-page="{p["page_num"]}">']
        for b in blocks:
            kind = b.get("kind", "Paragraph")
            raw_html = b.get("html", "")
            txt = html.escape(_xml_clean(b.get("text", "").strip()))
            if "<table" in raw_html.lower():
                sec.append(raw_html)
            elif kind == "Chapter" and txt:
                sec.append(f"<h1>{txt}</h1>")
            elif kind == "Heading" and txt:
                sec.append(f"<h2>{txt}</h2>")
            elif kind == "Section" and txt:
                sec.append(f"<h3>{txt}</h3>")
            elif kind == "Bold text" and txt:
                sec.append(f"<p><b>{txt.replace(chr(10), '<br/>')}</b></p>")
            elif kind == "Italic text" and txt:
                sec.append(f"<p><i>{txt.replace(chr(10), '<br/>')}</i></p>")
            elif txt:
                sec.append(f"<p>{_render_inline_html(b)}</p>")
        sec.append("</section>")
        body_parts.append("\n".join(sec))

    return f"""<!DOCTYPE html>
<html lang="my">
<head>
<meta charset="utf-8"/>
<title>{title}</title>
<style>
  body {{ font-family: "Pyidaungsu", "Noto Sans Myanmar", sans-serif; max-width: 780px; margin: 40px auto; line-height: 1.85; font-size: 16px; color: #1c1e21; padding: 0 20px; }}
  h1 {{ margin-top: 2em; font-size: 1.5em; border-bottom: 1px solid #ddd; padding-bottom: 6px; }}
  h2 {{ margin-top: 1.6em; font-size: 1.25em; }}
  h3 {{ margin-top: 1.2em; font-size: 1.08em; color: #333; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1em 0; }}
  th, td {{ border: 1px solid #bbb; padding: 6px 10px; text-align: left; }}
  section.page {{ margin-bottom: 1.5em; }}
</style>
</head>
<body>
<h1>{title}</h1>
{"".join(body_parts)}
</body>
</html>
"""


def export_docx_bytes(book: dict, pages_dir: Path) -> bytes:
    """Export to Word (.docx) using Pyidaungsu font, heading hierarchy (h1/h2/h3), bold/italic, native tables, and Picture-mode pages."""
    from docx import Document
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Pyidaungsu"
    normal.font.size = Pt(12)
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        from docx.oxml import OxmlElement

        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Pyidaungsu")

    preserve_breaks = bool(book.get("preserve_page_breaks", True))
    if preserve_breaks:
        normal.paragraph_format.space_after = Pt(3)
        normal.paragraph_format.line_spacing = 1.05
        s0 = doc.sections[0]
        s0.top_margin = Inches(0.55)
        s0.bottom_margin = Inches(0.55)
        s0.left_margin = Inches(0.65)
        s0.right_margin = Inches(0.65)

    cover_page = int(book.get("cover_page") or 0)
    if cover_page > 0:
        pages_list = book.get("pages") or []
        if 1 <= cover_page <= len(pages_list):
            c_img = pages_dir / pages_list[cover_page - 1].get("image_file", "")
            if c_img.is_file():
                doc.add_picture(str(c_img), width=Inches(5.8))
                doc.add_page_break()
    if not preserve_breaks:
        doc.add_heading(_xml_clean(book.get("title", "OCR Book")), level=0)
        author = _xml_clean(book.get("author", "")).strip()
        if author:
            ap = doc.add_paragraph(author)
            for run in ap.runs:
                run.font.name = "Pyidaungsu"
                run.font.size = Pt(13)
                run.italic = True

    h_mode = book.get("header_mode", "none")
    h_text = _xml_clean(book.get("title", "") if h_mode == "title" else (book.get("header_text", "") if h_mode == "custom" else "")).strip()
    f_text = _xml_clean(book.get("footer_text", "")).strip()
    p_pos = book.get("page_num_pos")
    p_fmt = book.get("page_num_fmt", "myanmar")
    start_mode = book.get("page_num_start_mode", "after_cover")
    start_num = max(1, int(book.get("page_num_start_num") or 1))
    if (not p_pos or (p_pos == "none" and "page_num_pos" not in book)) and start_mode == "custom_page" and int(book.get("page_num_start_page") or 1) > 1:
        p_pos = "bottom_center"
    p_pos = p_pos or "none"
    has_hf = bool(h_text or f_text or (p_pos and p_pos != "none"))

    # Determine which PDF page starts the numbered/headered Word section
    start_pdf_page = 1
    if start_mode == "first_chapter":
        for pg in book.get("pages", []):
            if pg.get("mode") != "skip" and any(not b.get("excluded") and b.get("kind") == "Chapter" for b in (pg.get("blocks") or [])):
                start_pdf_page = pg.get("page_num", 1)
                break
    elif start_mode == "custom_page":
        start_pdf_page = max(1, int(book.get("page_num_start_page") or 1))

    use_split_section = has_hf and (start_mode in ("first_chapter", "custom_page")) and start_pdf_page > 1
    target_section = doc.sections[0]
    section_switched = False
    has_body_content = False

    active_pages = [
        pg for pg in book.get("pages", [])
        if pg.get("mode", "ocr") != "skip" and not (preserve_breaks and cover_page > 0 and pg.get("page_num") == cover_page)
    ]
    for p_idx, p in enumerate(active_pages):
        mode = p.get("mode", "ocr")
        pnum = p.get("page_num", 1)
        just_switched_section = False
        if use_split_section and not section_switched and pnum >= start_pdf_page:
            from docx.enum.section import WD_SECTION
            target_section = doc.add_section(WD_SECTION.NEW_PAGE)
            if preserve_breaks:
                target_section.top_margin = Inches(0.55)
                target_section.bottom_margin = Inches(0.55)
                target_section.left_margin = Inches(0.65)
                target_section.right_margin = Inches(0.65)
            target_section.header.is_linked_to_previous = False
            target_section.footer.is_linked_to_previous = False
            section_switched = True
            just_switched_section = True
        elif preserve_breaks and p_idx > 0:
            doc.add_page_break()
            just_switched_section = True

        if mode == "picture":
            img_path = pages_dir / p.get("image_file", "")
            if img_path.is_file():
                doc.add_picture(str(img_path), width=Inches(6.0))
                has_body_content = True
            continue

        for b in _active_blocks(p):
            kind = b.get("kind", "Paragraph")
            raw_html = b.get("html", "")
            txt = b.get("text", "").strip()
            if "<table" in raw_html.lower():
                soup = BeautifulSoup(raw_html, "html.parser")
                tbl_el = soup.find("table")
                if tbl_el:
                    rows = tbl_el.find_all("tr")
                    if rows:
                        cols = max(len(r.find_all(["td", "th"])) for r in rows)
                        if cols > 0:
                            wtbl = doc.add_table(rows=len(rows), cols=cols)
                            wtbl.style = "Table Grid"
                            for ri, r in enumerate(rows):
                                cells = r.find_all(["td", "th"])
                                for ci, c in enumerate(cells[:cols]):
                                    wtbl.cell(ri, ci).text = _xml_clean(c.get_text(" ", strip=True))
                            has_body_content = True
                            just_switched_section = False
                            continue
            if not txt:
                continue
            if kind == "Chapter":
                if has_body_content and not just_switched_section:
                    doc.add_page_break()
                h = doc.add_heading(_xml_clean(txt), level=1)
                for run in h.runs:
                    run.font.name = "Pyidaungsu"
            elif kind == "Heading":
                h = doc.add_heading(_xml_clean(txt), level=2)
                for run in h.runs:
                    run.font.name = "Pyidaungsu"
            elif kind == "Section":
                h = doc.add_heading(_xml_clean(txt), level=3)
                for run in h.runs:
                    run.font.name = "Pyidaungsu"
            elif kind == "Bold text":
                _add_formatted_docx_paragraph(doc, txt, raw_html="", force_bold=True)
            elif kind == "Italic text":
                _add_formatted_docx_paragraph(doc, txt, raw_html="", force_italic=True)
            else:
                _add_formatted_docx_paragraph(doc, txt, raw_html=raw_html)
            has_body_content = True
            just_switched_section = False

    if has_hf:
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.shared import RGBColor

        sec = target_section
        if not use_split_section:
            sec.different_first_page_header_footer = True

        if p_pos and p_pos != "none":
            sectPr = sec._sectPr
            pgNumType = sectPr.find(qn("w:pgNumType"))
            if pgNumType is None:
                pgNumType = OxmlElement("w:pgNumType")
                sectPr.append(pgNumType)
            pgNumType.set(qn("w:fmt"), "myanmar" if p_fmt == "myanmar" else "decimal")
            pgNumType.set(qn("w:start"), str(start_num))

        def _append_page_field(paragraph):
            def _make_rPr():
                rPr_f = OxmlElement("w:rPr")
                rF = OxmlElement("w:rFonts")
                for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                    rF.set(qn(a), "Pyidaungsu")
                rPr_f.append(rF)
                sz = OxmlElement("w:sz")
                sz.set(qn("w:val"), "20")
                rPr_f.append(sz)
                return rPr_f

            for kind, val in (
                ("begin", None),
                ("instr", " PAGE "),
                ("separate", None),
                ("text", str(start_num)),
                ("end", None),
            ):
                r = OxmlElement("w:r")
                r.append(_make_rPr())
                if kind in ("begin", "separate", "end"):
                    fc = OxmlElement("w:fldChar")
                    fc.set(qn("w:fldCharType"), kind)
                    r.append(fc)
                elif kind == "instr":
                    it = OxmlElement("w:instrText")
                    it.set(qn("xml:space"), "preserve")
                    it.text = val
                    r.append(it)
                else:
                    t = OxmlElement("w:t")
                    t.text = val
                    r.append(t)
                paragraph._p.append(r)

        if h_text or p_pos in ("top_right", "top_center"):
            from docx.enum.text import WD_TAB_ALIGNMENT
            hp = sec.header.paragraphs[0]
            if p_pos == "top_right" and h_text:
                hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                usable_w = (sec.page_width or Inches(8.5)) - (sec.left_margin or Inches(0.65)) - (sec.right_margin or Inches(0.65))
                hp.paragraph_format.tab_stops.add_tab_stop(usable_w // 2, WD_TAB_ALIGNMENT.CENTER)
                hp.paragraph_format.tab_stops.add_tab_stop(usable_w, WD_TAB_ALIGNMENT.RIGHT)
                hr = hp.add_run("\t" + h_text + "\t")
                hr.font.name = "Pyidaungsu"
                hr.font.size = Pt(10)
                hr.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                _append_page_field(hp)
            else:
                hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT if p_pos == "top_right" else WD_ALIGN_PARAGRAPH.CENTER
                if h_text:
                    hr = hp.add_run(h_text + ("   |   " if p_pos == "top_center" else ""))
                    hr.font.name = "Pyidaungsu"
                    hr.font.size = Pt(10)
                    hr.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
                if p_pos in ("top_right", "top_center"):
                    _append_page_field(hp)

        if f_text or p_pos in ("bottom_center", "bottom_right"):
            fp = sec.footer.paragraphs[0]
            fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT if (p_pos == "bottom_right" and not f_text) else WD_ALIGN_PARAGRAPH.CENTER
            if f_text:
                fr = fp.add_run(f_text + ("   |   " if p_pos in ("bottom_center", "bottom_right") else ""))
                fr.font.name = "Pyidaungsu"
                fr.font.size = Pt(10)
                fr.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
            if p_pos in ("bottom_center", "bottom_right"):
                _append_page_field(fp)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_epub_bytes(book: dict, pages_dir: Path | None = None) -> bytes:
    """Pure-Python EPUB 3 exporter with Burmese UTF-8 XHTML, multi-file chapter splitting, and TOC."""
    title = html.escape(_xml_clean(book.get("title", "OCR Book")))
    author_clean = _xml_clean(book.get("author", "")).strip()
    author_xml = f"<dc:creator>{html.escape(author_clean)}</dc:creator>" if author_clean else ""
    cover_bytes = None
    cover_page = int(book.get("cover_page") or 0)
    if pages_dir and cover_page > 0:
        pl = book.get("pages") or []
        if 1 <= cover_page <= len(pl):
            cp = pages_dir / pl[cover_page - 1].get("image_file", "")
            if cp.is_file():
                if cp.suffix.lower() in (".jpg", ".jpeg"):
                    import io as _io
                    from PIL import Image as _Img
                    _buf = _io.BytesIO()
                    _Img.open(cp).convert("RGB").save(_buf, format="PNG")
                    cover_bytes = _buf.getvalue()
                else:
                    cover_bytes = cp.read_bytes()
    cover_manifest_xml = '<item id="cover-img" href="cover.png" media-type="image/png" properties="cover-image"/>' if cover_bytes else ""
    book_id = book.get("id", "surya-book")

    chapters: List[tuple[str, List[str]]] = []
    cur_title = title
    cur_items: List[str] = [f"<h1>{title}</h1>"]
    toc_items: List[str] = []
    h_idx = 0

    for p in book.get("pages", []):
        if p.get("mode") == "skip":
            continue
        blocks = _active_blocks(p)
        if not blocks:
            continue
        for b in blocks:
            kind = b.get("kind", "Paragraph")
            raw_html = b.get("html", "")
            txt = html.escape(_xml_clean(b.get("text", "").strip()))
            if "<table" in raw_html.lower():
                cur_items.append(raw_html)
            elif kind == "Chapter" and txt:
                if len(cur_items) > 1 or chapters:
                    chapters.append((cur_title, cur_items))
                cur_title = txt
                ch_file = f"ch_{len(chapters) + 1:03d}.xhtml"
                cur_items = [f'<h1 id="ch-top">{txt}</h1>']
                toc_items.append(f'<li><a href="{ch_file}#ch-top">{txt}</a></li>')
            elif kind == "Heading" and txt:
                h_idx += 1
                hid = f"h-{h_idx}"
                ch_file = f"ch_{len(chapters) + 1:03d}.xhtml"
                cur_items.append(f'<h2 id="{hid}">{txt}</h2>')
                toc_items.append(f'<li><a href="{ch_file}#{hid}">{txt}</a></li>')
            elif kind == "Section" and txt:
                cur_items.append(f"<h3>{txt}</h3>")
            elif kind == "Bold text" and txt:
                cur_items.append(f"<p><b>{txt.replace(chr(10), '<br/>')}</b></p>")
            elif kind == "Italic text" and txt:
                cur_items.append(f"<p><i>{txt.replace(chr(10), '<br/>')}</i></p>")
            elif txt:
                cur_items.append(f"<p>{_render_inline_html(b)}</p>")

    if cur_items:
        chapters.append((cur_title, cur_items))

    manifest_items = []
    spine_items = []
    for idx, (ct, _) in enumerate(chapters, 1):
        fname = f"ch_{idx:03d}.xhtml"
        manifest_items.append(f'<item id="ch{idx}" href="{fname}" media-type="application/xhtml+xml"/>')
        spine_items.append(f'<itemref idref="ch{idx}"/>')

    toc_list_html = "\n".join(toc_items) if toc_items else f'<li><a href="ch_001.xhtml">{title}</a></li>'

    nav_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><title>Table of Contents</title></head>
<body><nav epub:type="toc"><h1>Contents</h1><ol>{toc_list_html}</ol></nav></body>
</html>
"""
    manifest_str = "\n    ".join(manifest_items)
    content_opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="uid">urn:uuid:{book_id}</dc:identifier>
    <dc:title>{title}</dc:title>
    {author_xml}
    <dc:language>my</dc:language>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    {manifest_str}
    <item id="css" href="style.css" media-type="text/css"/>
    {cover_manifest_xml}
  </manifest>
  <spine>{" ".join(spine_items)}</spine>
</package>
"""
    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""
    style_css = 'body { font-family: "Pyidaungsu", "Noto Sans Myanmar", serif; line-height: 1.8; }\nh1, h2, h3 { font-weight: bold; }\n'

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        for idx, (ct, items) in enumerate(chapters, 1):
            items_str = "\n".join(items)
            ch_xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="my">
<head><title>{ct}</title><link rel="stylesheet" href="style.css"/></head>
<body>
{items_str}
</body>
</html>
"""
            zf.writestr(f"OEBPS/ch_{idx:03d}.xhtml", ch_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", style_css, compress_type=zipfile.ZIP_DEFLATED)
        if cover_bytes:
            zf.writestr("OEBPS/cover.png", cover_bytes, compress_type=zipfile.ZIP_STORED)
    return buf.getvalue()


def export_chapters_docx_zip(book: dict, pages_dir: Path) -> bytes:
    """Split book at Chapter (h1) blocks and export each chapter as a separate Pyidaungsu .docx inside a ZIP."""
    chapters: List[tuple[str, List[dict]]] = []
    cur_title = "00_Front_Matter"
    cur_pages: List[dict] = []

    for p in book.get("pages", []):
        if p.get("mode") == "skip":
            continue
        if p.get("mode") == "picture":
            cur_pages.append(p)
            continue
        blocks = _active_blocks(p)
        cur_page_blocks: List[dict] = []
        for b in blocks:
            if b.get("kind") == "Chapter" and (b.get("text") or "").strip():
                if cur_page_blocks:
                    p_copy = dict(p)
                    p_copy["blocks"] = cur_page_blocks
                    cur_pages.append(p_copy)
                    cur_page_blocks = []
                if cur_pages:
                    chapters.append((cur_title, cur_pages))
                safe_t = re.sub(r'[\\/:*?"<>|\s]+', "_", (b.get("text") or "").strip())[:40]
                cur_title = f"{len(chapters) + 1:02d}_{safe_t}"
                cur_pages = []
            cur_page_blocks.append(b)
        if cur_page_blocks:
            p_copy = dict(p)
            p_copy["blocks"] = cur_page_blocks
            cur_pages.append(p_copy)

    if cur_pages:
        chapters.append((cur_title, cur_pages))

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for idx, (cname, cpages) in enumerate(chapters, 1):
            sub_book = {
                "title": cname.replace("_", " "),
                "author": book.get("author", ""),
                "cover_page": book.get("cover_page") if idx == 1 else 0,
                "header_mode": book.get("header_mode", "none"),
                "header_text": book.get("header_text", ""),
                "footer_text": book.get("footer_text", ""),
                "page_num_pos": book.get("page_num_pos", "none"),
                "page_num_fmt": book.get("page_num_fmt", "myanmar"),
                "pages": cpages,
            }
            docx_bytes = export_docx_bytes(sub_book, pages_dir)
            zf.writestr(f"{cname}.docx", docx_bytes)
    return buf.getvalue()
