#!/usr/bin/env python3
"""
sitaka_docx_export.py - Lossless Markdown to 1-column A4 academic journal DOCX exporter.

Bundled with /sitaka-export (Sitaka Academic Research Suite).
Enforces uniform Times New Roman XML font bindings, stateful nested inline formatting
(***, **, *), 16-cm 3-rule academic Open Tables (w:tblHeader + w:cantSplit),
page-2+ automatic PAGE numbering, hanging-indent bibliographies (EN/ID),
optional blinded output (omitting author block and clearing file author metadata),
and automated post-export verification.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import nsdecls, qn
    from docx.shared import Cm, Pt
except ImportError as exc:  # pragma: no cover - handled cleanly on CLI invocation
    Document = None  # type: ignore[assignment]
    _IMPORT_ERROR: Optional[ImportError] = exc
else:
    _IMPORT_ERROR = None


def _require_python_docx() -> None:
    if _IMPORT_ERROR is not None:
        raise RuntimeError(
            "python-docx is required for sitaka_docx_export.py. "
            "Install via `pip install -e '.[export]'` or run via "
            "`uv run --with python-docx python skills/sitaka-export/scripts/sitaka_docx_export.py ...`."
        ) from _IMPORT_ERROR


def set_run_font(run, size_pt: float, bold: bool = False, italic: bool = False) -> None:
    """Apply Times New Roman consistently across ASCII, EastAsia, and Complex Script."""
    run.font.name = "Times New Roman"
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.rFonts
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(attr), "Times New Roman")


def add_formatted_runs(
    paragraph,
    text: str,
    size_pt: float,
    base_bold: bool = False,
    base_italic: bool = False,
) -> None:
    """Parse ***, **, and * (including nested combinations) into Word runs."""
    bold = base_bold
    italic = base_italic
    buf: List[str] = []
    i = 0
    n = len(text)

    def flush() -> None:
        if buf:
            run = paragraph.add_run("".join(buf))
            set_run_font(run, size_pt, bold=bold, italic=italic)
            buf.clear()

    while i < n:
        if text[i : i + 3] == "***":
            flush()
            bold = not bold
            italic = not italic
            i += 3
        elif text[i : i + 2] == "**":
            flush()
            bold = not bold
            i += 2
        elif text[i] == "*":
            flush()
            italic = not italic
            i += 1
        else:
            buf.append(text[i])
            i += 1
    flush()


def add_page_number_footer(section) -> None:
    """Add automatic right-aligned page number (9 pt Times New Roman) from page 2."""
    section.different_first_page_header_footer = True
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    fld_begin = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instr = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fld_sep = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fld_end = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))

    for xml_el, text_val in (
        (fld_begin, None),
        (instr, None),
        (fld_sep, None),
        (None, "2"),
        (fld_end, None),
    ):
        run = p.add_run(text_val) if text_val is not None else p.add_run()
        set_run_font(run, 9.0)
        if xml_el is not None:
            run._r.append(xml_el)


def set_cell_margins(cell, top_pt: float = 3, bottom_pt: float = 3, left_pt: float = 4, right_pt: float = 4) -> None:
    """Set cell padding in twips (1 pt = 20 dxa)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.first_child_found_in("w:tcMar")
    if tcMar is None:
        tcMar = OxmlElement("w:tcMar")
        tcPr.append(tcMar)
    for side, pts in (("top", top_pt), ("bottom", bottom_pt), ("left", left_pt), ("right", right_pt)):
        el = tcMar.find(qn(f"w:{side}"))
        if el is None:
            el = OxmlElement(f"w:{side}")
            tcMar.append(el)
        el.set(qn("w:w"), str(int(pts * 20)))
        el.set(qn("w:type"), "dxa")


def set_cell_borders(cell, top_sz: Optional[str] = None, bottom_sz: Optional[str] = None) -> None:
    """Configure Open Table borders on a cell (no vertical or inner borders)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = tcPr.first_child_found_in("w:tcBorders")
    if tcBorders is None:
        tcBorders = OxmlElement("w:tcBorders")
        tcPr.append(tcBorders)

    specs = {
        "top": top_sz,
        "bottom": bottom_sz,
        "left": None,
        "right": None,
        "insideH": None,
        "insideV": None,
    }
    for edge, sz in specs.items():
        el = tcBorders.find(qn(f"w:{edge}"))
        if el is None:
            el = OxmlElement(f"w:{edge}")
            tcBorders.append(el)
        if sz:
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), sz)
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), "000000")
        else:
            el.set(qn("w:val"), "none")


def set_table_borders_none(table) -> None:
    """Clear table-level borders so cell-level Open Table borders govern cleanly."""
    tblPr = table._tbl.tblPr
    tblBorders = tblPr.first_child_found_in("w:tblBorders")
    if tblBorders is None:
        tblBorders = OxmlElement("w:tblBorders")
        tblPr.append(tblBorders)
    for edge in ("top", "bottom", "left", "right", "insideH", "insideV"):
        el = tblBorders.find(qn(f"w:{edge}"))
        if el is None:
            el = OxmlElement(f"w:{edge}")
            tblBorders.append(el)
        el.set(qn("w:val"), "none")


def parse_md_table(lines: List[str]) -> Tuple[List[str], List[List[str]]]:
    """Parse Markdown pipe-table lines into header and body rows."""
    rows: List[List[str]] = []
    for idx, raw in enumerate(lines):
        stripped = raw.strip()
        if idx == 1 and re.match(r"^\|[\s:\-|]+\|$", stripped):
            continue
        parts = [c.strip() for c in stripped.strip("|").split("|")]
        rows.append(parts)
    return rows[0], rows[1:]


def add_open_table(doc, table_lines: List[str]) -> None:
    """Render an academic 16-cm Open Table with 3 horizontal borders, tblHeader, and cantSplit."""
    headers, body_rows = parse_md_table(table_lines)
    ncols = len(headers)
    total_rows = 1 + len(body_rows)

    table = doc.add_table(rows=total_rows, cols=ncols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders_none(table)

    if ncols == 5:
        col_widths = [Cm(1.0), Cm(3.2), Cm(2.4), Cm(2.8), Cm(6.6)]
    elif ncols == 4:
        col_widths = [Cm(3.2), Cm(4.2), Cm(4.2), Cm(4.4)]
    else:
        col_widths = [Cm(16.0 / ncols)] * ncols

    all_rows = [headers] + body_rows
    for r_idx, row_data in enumerate(all_rows):
        row = table.rows[r_idx]
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if r_idx == 0:
            trPr.append(OxmlElement("w:tblHeader"))

        is_header = r_idx == 0
        is_last = r_idx == total_rows - 1
        top_sz = "8" if is_header else None  # 1 pt
        bottom_sz = "6" if is_header else ("8" if is_last else None)  # 0.75 pt / 1 pt

        for c_idx in range(ncols):
            cell = row.cells[c_idx]
            cell.width = col_widths[c_idx]
            set_cell_margins(cell, top_pt=3, bottom_pt=3, left_pt=4, right_pt=4)
            set_cell_borders(cell, top_sz=top_sz, bottom_sz=bottom_sz)

            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.first_line_indent = Pt(0)

            cell_text = row_data[c_idx] if c_idx < len(row_data) else ""
            add_formatted_runs(p, cell_text, size_pt=9.5, base_bold=is_header)


def add_author_block(
    doc,
    author: Optional[str] = None,
    affiliation: Optional[str] = None,
    email: Optional[str] = None,
) -> int:
    """Insert optional author block below title; returns injected word count."""
    entries: List[Tuple[str, float, bool, bool]] = []
    if author and author.strip():
        entries.append((author.strip(), 11.0, True, False))
    if affiliation and affiliation.strip():
        entries.append((affiliation.strip(), 10.0, False, False))
    if email and email.strip():
        entries.append((email.strip(), 10.0, False, True))

    if not entries:
        return 0

    injected_words = 0
    for idx, (val, size_pt, bold, italic) in enumerate(entries):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(12 if idx == len(entries) - 1 else 2)
        run = p.add_run(val)
        set_run_font(run, size_pt, bold=bold, italic=italic)
        injected_words += len(re.findall(r"\S+", val))
    return injected_words


def convert_markdown_to_docx(
    md_path: Path,
    docx_path: Path,
    author: Optional[str] = None,
    affiliation: Optional[str] = None,
    email: Optional[str] = None,
) -> int:
    """Convert Markdown manuscript to formatted 1-column A4 .docx.

    Returns the number of words added by the optional author block.
    """
    _require_python_docx()
    lines = md_path.read_text(encoding="utf-8").splitlines()

    doc = Document()
    # Scrub author metadata by default for safe double-blind submissions
    doc.core_properties.author = author.strip() if (author and author.strip()) else ""

    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)
    section.header_distance = Cm(1.25)
    section.footer_distance = Cm(1.25)
    add_page_number_footer(section)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(11)

    i = 0
    n = len(lines)
    after_heading = False
    in_abstract_section = False
    in_bibliography = False
    author_inserted = False
    author_words = 0

    while i < n:
        raw = lines[i]
        stripped = raw.strip()

        if not stripped or stripped == "---":
            i += 1
            continue

        # Table block
        if stripped.startswith("|") and stripped.endswith("|"):
            tbl_lines: List[str] = []
            while i < n and lines[i].strip().startswith("|") and lines[i].strip().endswith("|"):
                tbl_lines.append(lines[i])
                i += 1
            add_open_table(doc, tbl_lines)
            after_heading = False
            continue

        # Title (#)
        if stripped.startswith("# ") and not stripped.startswith("## "):
            title_text = stripped[2:].strip()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(10)
            add_formatted_runs(p, title_text, size_pt=14.0, base_bold=True)
            if not author_inserted:
                author_words = add_author_block(doc, author=author, affiliation=affiliation, email=email)
                author_inserted = True
            after_heading = True
            i += 1
            continue

        # Secondary translated title line right below title/author block
        if stripped.startswith("**English Title:**") or stripped.startswith("**Judul Bahasa Inggris:**"):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(10)
            add_formatted_runs(p, stripped, size_pt=10.0)
            after_heading = False
            i += 1
            continue

        # Heading 1 (##)
        if stripped.startswith("## "):
            h_text = stripped[3:].strip()
            lower_h = h_text.lower()
            in_abstract_section = lower_h in ("abstrak", "abstract")
            in_bibliography = lower_h in ("daftar pustaka", "references", "bibliography")

            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.keep_with_next = True
            if in_abstract_section:
                p.paragraph_format.left_indent = Cm(1.0)
                p.paragraph_format.right_indent = Cm(1.0)
                add_formatted_runs(p, h_text, size_pt=10.0, base_bold=True)
            else:
                add_formatted_runs(p, h_text, size_pt=12.0, base_bold=True)
            after_heading = True
            i += 1
            continue

        # Heading 2 (###)
        if stripped.startswith("### "):
            in_abstract_section = False
            in_bibliography = False
            h_text = stripped[4:].strip()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            add_formatted_runs(p, h_text, size_pt=11.0, base_bold=True)
            after_heading = True
            i += 1
            continue

        # Heading 3 (####)
        if stripped.startswith("#### "):
            in_abstract_section = False
            in_bibliography = False
            h_text = stripped[5:].strip()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.keep_with_next = True
            add_formatted_runs(p, h_text, size_pt=11.0, base_bold=True, base_italic=True)
            after_heading = True
            i += 1
            continue

        # Blockquote (>)
        if stripped.startswith("> "):
            q_text = stripped[2:].strip()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.right_indent = Cm(1.0)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            add_formatted_runs(p, q_text, size_pt=10.0)
            after_heading = False
            i += 1
            continue

        # Abstract / Keywords paragraphs
        if in_abstract_section or stripped.startswith("**Kata Kunci:**") or stripped.startswith("**Keywords:**"):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.right_indent = Cm(1.0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(6)
            add_formatted_runs(p, stripped, size_pt=10.0)
            after_heading = False
            i += 1
            continue

        # Bibliography entries (hanging indent)
        if in_bibliography:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.first_line_indent = Cm(-1.0)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(4)
            add_formatted_runs(p, stripped, size_pt=10.0)
            after_heading = False
            i += 1
            continue

        # Table caption directly above a table
        next_nonempty = next((lines[j].strip() for j in range(i + 1, n) if lines[j].strip()), "")
        if next_nonempty.startswith("|") and stripped.startswith("**") and stripped.endswith("**"):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            add_formatted_runs(p, stripped, size_pt=10.0)
            after_heading = False
            i += 1
            continue

        # Numbered list (1. ...) or bullet list (- ... / * ...)
        if re.match(r"^\d+\.\s+", stripped) or re.match(r"^[-*]\s+", stripped):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.left_indent = Cm(0.75)
            p.paragraph_format.first_line_indent = Cm(-0.5)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(4)
            if re.match(r"^[-*]\s+", stripped):
                item_text = "• " + stripped[2:].strip()
            else:
                item_text = stripped
            add_formatted_runs(p, item_text, size_pt=11.0)
            after_heading = False
            i += 1
            continue

        # Standard Body Paragraph
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.first_line_indent = Cm(0.0) if after_heading else Cm(1.0)
        add_formatted_runs(p, stripped, size_pt=11.0)
        after_heading = False
        i += 1

    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))
    return author_words


def verify_conversion(md_path: Path, docx_path: Path, author_words: int = 0) -> Dict[str, int | bool]:
    """Compare word count, table count, and raw markers between source .md and output .docx."""
    _require_python_docx()
    md_text = md_path.read_text(encoding="utf-8")
    md_lines = md_text.splitlines()

    md_clean_lines: List[str] = []
    md_table_count = 0
    in_tbl = False
    for raw in md_lines:
        s = raw.strip()
        if s == "---":
            continue
        if s.startswith("|") and s.endswith("|"):
            if not in_tbl:
                md_table_count += 1
                in_tbl = True
            if re.match(r"^\|[\s:\-|]+\|$", s):
                continue
            cells = [re.sub(r"\*+", "", c.strip()) for c in s.strip("|").split("|")]
            md_clean_lines.append(" ".join(cells))
            continue
        in_tbl = False
        s_clean = re.sub(r"^#{1,6}\s+", "", s)
        s_clean = re.sub(r"^>\s+", "", s_clean)
        s_clean = re.sub(r"^[-*]\s+", "• ", s_clean)
        s_clean = re.sub(r"\*+", "", s_clean)
        md_clean_lines.append(s_clean)

    md_words = len(re.findall(r"\S+", "\n".join(md_clean_lines)))

    doc = Document(str(docx_path))
    docx_chunks: List[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            docx_chunks.append(p.text.strip())
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                if cell.text.strip():
                    docx_chunks.append(cell.text.strip())

    docx_full = "\n".join(docx_chunks)
    docx_words = len(re.findall(r"\S+", docx_full))
    docx_body_words = docx_words - author_words
    docx_table_count = len(doc.tables)
    raw_markers = len(re.findall(r"(\*\*|##)", docx_full))
    passed = (md_words == docx_body_words) and (md_table_count == docx_table_count) and (raw_markers == 0)

    return {
        "md_words": md_words,
        "docx_total_words": docx_words,
        "author_words": author_words,
        "docx_body_words": docx_body_words,
        "md_tables": md_table_count,
        "docx_tables": docx_table_count,
        "raw_markers": raw_markers,
        "passed": passed,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sitaka_docx_export.py",
        description="Convert a Markdown academic manuscript to a lossless 1-column A4 journal .docx.",
    )
    parser.add_argument("input_md", type=Path, help="Path to source Markdown manuscript (.md).")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Destination .docx path (defaults to <input_stem>.docx next to input).",
    )
    parser.add_argument("--author", default=None, help="Optional author name (omit for blinded copy).")
    parser.add_argument("--affiliation", default=None, help="Optional affiliation line (omit for blinded copy).")
    parser.add_argument("--email", default=None, help="Optional email/ORCID line (omit for blinded copy).")
    parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Skip post-export word/table/marker verification check.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    src: Path = args.input_md
    if not src.is_file():
        print(f"Error: input file not found: {src}", file=sys.stderr)
        return 2

    dst: Path = args.output if args.output is not None else src.with_suffix(".docx")
    try:
        author_words = convert_markdown_to_docx(
            src,
            dst,
            author=args.author,
            affiliation=args.affiliation,
            email=args.email,
        )
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.no_verify:
        print(f"Output DOCX: {dst}")
        return 0

    report = verify_conversion(src, dst, author_words=author_words)
    print(f"Output DOCX       : {dst}")
    print(f"MD content words  : {report['md_words']}")
    print(f"DOCX total words  : {report['docx_total_words']} (author block: {report['author_words']})")
    print(f"DOCX body words   : {report['docx_body_words']}")
    print(f"Tables (.md/.docx): {report['md_tables']} / {report['docx_tables']}")
    print(f"Raw ** or ## left : {report['raw_markers']}")
    print(f"Verification gate : {'PASS' if report['passed'] else 'FAIL'}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
