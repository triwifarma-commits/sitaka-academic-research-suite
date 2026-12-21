# /// script
# requires-python = ">=3.9"
# dependencies = ["lxml", "python-docx"]
# ///
"""
heading_manager.py - Unified MS Word Heading, Margin, Page Numbering, Book & Multilingual Typography CLI.

Supports OOXML heading extraction & auditing, multi-preset heading & page-layout styling,
Roman/Arabic section page numbering, native SEQ captions + TOC/LOT/LOF fields,
print-ready book typesetting, and English/Indonesian/Arabic (BiDi/RTL) typography.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor
from lxml import etree

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
PRESETS_PATH = SKILL_DIR / "resources" / "presets.json"

PAPER_SIZES_CM: dict[str, tuple[float, float]] = {
    "A4": (21.0, 29.7),
    "LETTER": (21.59, 27.94),
    "F4": (21.5, 33.0),
    "UNESCO": (15.5, 23.0),
    "B5": (18.2, 25.7),
    "A5": (14.8, 21.0),
    "14X20": (14.0, 20.0),
    "13X19": (13.0, 19.0),
}

CALLOUT_STYLES: dict[str, tuple[str, str, str]] = {
    "NOTE": ("Note", "1F4E79", "EEF4FA"),
    "TIP": ("Tip", "2E7D32", "EDF7EE"),
    "IMPORTANT": ("Important", "6A1B9A", "F5EEF8"),
    "WARNING": ("Warning", "C65102", "FEF3EB"),
}

ARABIC_RANGE = r"\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF"
ARABIC_CHAR_RE = re.compile(f"[{ARABIC_RANGE}]")
ARABIC_SEGMENT_RE = re.compile(f"([{ARABIC_RANGE}](?:[{ARABIC_RANGE}\\s\\u060C\\u061B\\u061F\\u06400-9\\u0660-\\u0669(),.:;\"'«»-]*[{ARABIC_RANGE}])?)")

ARABIC_ORDINALS_MASC = [
    "الأول", "الثاني", "الثالث", "الرابع", "الخامس",
    "السادس", "السابع", "الثامن", "التاسع", "العاشر",
]
ARABIC_ADVERBS = [
    "أولاً", "ثانياً", "ثالثاً", "رابعاً", "خامساً",
    "سادساً", "سابعاً", "ثامناً", "تاسعاً", "عاشراً",
]


def has_arabic(text: str) -> bool:
    return bool(ARABIC_CHAR_RE.search(text))


def is_predominantly_arabic(text: str) -> bool:
    ar_count = len(ARABIC_CHAR_RE.findall(text))
    if ar_count == 0:
        return False
    latin_count = len(re.findall(r"[A-Za-z]", text))
    return ar_count >= latin_count and ar_count >= 2


def split_bidi_segments(text: str) -> list[tuple[str, bool]]:
    """Split text into [(segment, is_arabic), ...] preserving punctuation/spaces inside Arabic runs."""
    if not has_arabic(text):
        return [(text, False)]
    parts: list[tuple[str, bool]] = []
    pos = 0
    for m in ARABIC_SEGMENT_RE.finditer(text):
        if m.start() > pos:
            parts.append((text[pos:m.start()], False))
        parts.append((m.group(0), True))
        pos = m.end()
    if pos < len(text):
        parts.append((text[pos:], False))
    return parts

ALIGN_MAP = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}

ROMAN_NUMERALS = [
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
    (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
    (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
]


@dataclass
class HeadingRecord:
    number: str | None
    text: str
    level: int
    style: str


def to_roman(num: int) -> str:
    if num <= 0:
        return str(num)
    out: list[str] = []
    rem = num
    for val, sym in ROMAN_NUMERALS:
        while rem >= val:
            out.append(sym)
            rem -= val
    return "".join(out)


PRESET_ALIASES: dict[str, str] = {
    # Legacy full preset IDs (backward compatibility)
    "akademik-id-skripsi": "thesis-id",
    "akademik-id-makalah": "paper-id",
    "jurnal-internasional": "journal-intl",
    "laporan-sop": "report-sop",
    "buku-ajar-unesco": "book-textbook-unesco",
    "buku-nonfiksi-a5": "book-nonfiction-a5",
    "buku-novel": "book-novel",
    "akademik-ar-kitab": "book-arabic-rtl",
    "buku-sejarah-saku": "book-history-pocket",
    # Short aliases (English + Indonesian)
    "skripsi": "thesis-id",
    "thesis": "thesis-id",
    "makalah": "paper-id",
    "paper": "paper-id",
    "jurnal": "journal-intl",
    "journal": "journal-intl",
    "sop": "report-sop",
    "report": "report-sop",
    "buku-ajar": "book-textbook-unesco",
    "textbook": "book-textbook-unesco",
    "nonfiksi": "book-nonfiction-a5",
    "nonfiction": "book-nonfiction-a5",
    "novel": "book-novel",
    "buku-sejarah": "book-history-pocket",
    "saku": "book-history-pocket",
    "history": "book-history-pocket",
    "kitab-arab": "book-arabic-rtl",
    "arab": "book-arabic-rtl",
    "arabic": "book-arabic-rtl",
    "buku-en": "book-en-academic",
    "english": "book-en-academic",
}

BOOK_PRESETS = {
    "book-textbook-unesco",
    "book-nonfiction-a5",
    "book-novel",
    "book-history-pocket",
    "book-arabic-rtl",
    "book-en-academic",
}
FRONT_MATTER_PRESETS = {"thesis-id", "paper-id"}


def resolve_preset_name(name: str, presets: dict[str, Any]) -> str:
    key = name.strip().lower()
    resolved = PRESET_ALIASES.get(key, key)
    if resolved not in presets:
        valid = ", ".join(sorted(presets.keys()))
        raise ValueError(f"Unknown preset '{name}'. Available presets: {valid}")
    return resolved


def load_presets() -> dict[str, Any]:
    with PRESETS_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def parse_margins(margin_str: str) -> dict[str, float]:
    parts = [p.strip() for p in margin_str.split(",")]
    if len(parts) != 4:
        raise ValueError("Margins must be 4 comma-separated cm values: TOP,LEFT,BOTTOM,RIGHT (e.g. 4,4,3,3)")
    top, left, bottom, right = (float(p) for p in parts)
    return {"top": top, "left": left, "bottom": bottom, "right": right}


def set_rfonts(rPr, font_name: str, arabic_font: str | None = None) -> None:
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        rFonts.set(qn(attr), font_name)
    rFonts.set(qn("w:cs"), arabic_font or font_name)


def set_run_lang(rPr, latin_lang: str = "id-ID", bidi_lang: str = "ar-SA") -> None:
    lang = rPr.find(qn("w:lang"))
    if lang is None:
        lang = OxmlElement("w:lang")
        rPr.append(lang)
    lang.set(qn("w:val"), latin_lang)
    lang.set(qn("w:bidi"), bidi_lang)


def set_run_cs_size(rPr, size_pt: float) -> None:
    szCs = rPr.find(qn("w:szCs"))
    if szCs is None:
        szCs = OxmlElement("w:szCs")
        rPr.append(szCs)
    szCs.set(qn("w:val"), str(int(round(size_pt * 2))))


def set_run_rtl(rPr, rtl: bool = True) -> None:
    existing = rPr.find(qn("w:rtl"))
    if rtl and existing is None:
        rPr.append(OxmlElement("w:rtl"))
    elif not rtl and existing is not None:
        rPr.remove(existing)


def set_paragraph_bidi(paragraph, rtl: bool = True) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    existing = pPr.find(qn("w:bidi"))
    if rtl and existing is None:
        pPr.append(OxmlElement("w:bidi"))
    elif not rtl and existing is not None:
        pPr.remove(existing)


def mark_paragraph_rtl(paragraph) -> None:
    """Set RTL direction on a paragraph and on every run it already contains."""
    set_paragraph_bidi(paragraph, True)
    for run in paragraph.runs:
        set_run_rtl(run._r.get_or_add_rPr(), True)


def set_section_bidi(section, rtl: bool = True) -> None:
    sectPr = section._sectPr
    existing = sectPr.find(qn("w:bidi"))
    if rtl and existing is None:
        sectPr.append(OxmlElement("w:bidi"))
    elif not rtl and existing is not None:
        sectPr.remove(existing)


def apply_line_spacing(pf, spec: float | int | str) -> None:
    if isinstance(spec, (int, float)):
        pf.line_spacing = float(spec)
        return
    s = str(spec).strip().lower()
    if s.startswith("exact:") and s.endswith("pt"):
        pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        pf.line_spacing = Pt(float(s[6:-2]))
    elif s.startswith("atleast:") and s.endswith("pt"):
        pf.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
        pf.line_spacing = Pt(float(s[8:-2]))
    elif s.endswith("pt"):
        pf.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
        pf.line_spacing = Pt(float(s[:-2]))
    else:
        pf.line_spacing = float(s)


def apply_style_font(style, font_name: str, size_pt: float, color_hex: str,
                     bold: bool | None = None, italic: bool | None = None,
                     arabic_font: str | None = None, arabic_size_pt: float | None = None,
                     lang: str = "id-ID", rtl: bool = False) -> None:
    style.font.name = font_name
    style.font.size = Pt(size_pt)
    style.font.color.rgb = RGBColor.from_string(color_hex)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    rPr = style.element.get_or_add_rPr()
    set_rfonts(rPr, font_name, arabic_font=arabic_font)
    if arabic_size_pt is not None:
        set_run_cs_size(rPr, arabic_size_pt)
    set_run_lang(rPr, latin_lang=lang, bidi_lang="ar-SA")
    if rtl:
        set_run_rtl(rPr, True)


def set_run_font(run, font_name: str, size_pt: float | None = None, color_hex: str | None = None,
                 arabic_font: str | None = None, arabic_size_pt: float | None = None,
                 lang: str | None = None, is_rtl: bool = False) -> None:
    run.font.name = font_name
    if size_pt is not None:
        run.font.size = Pt(size_pt)
    if color_hex is not None:
        run.font.color.rgb = RGBColor.from_string(color_hex)
    rPr = run._r.get_or_add_rPr()
    set_rfonts(rPr, font_name, arabic_font=arabic_font)
    if arabic_size_pt is not None:
        set_run_cs_size(rPr, arabic_size_pt)
    if lang:
        set_run_lang(rPr, latin_lang=lang, bidi_lang="ar-SA")
    if is_rtl:
        set_run_rtl(rPr, True)


def add_bidi_text_runs(paragraph, text: str, latin_font: str, latin_size_pt: float,
                       color_hex: str, typo: dict[str, Any] | None = None,
                       bold: bool = False, italic: bool = False, strike: bool = False) -> None:
    t = typo or {}
    ar_font = t.get("arabic_font", "Amiri")
    ar_size = float(t.get("arabic_size_pt", latin_size_pt + 2))
    lang = t.get("lang", "id-ID")
    force_rtl = bool(t.get("rtl", False))

    for seg, is_ar in split_bidi_segments(text):
        if not seg:
            continue
        r = paragraph.add_run(seg)
        if bold:
            r.bold = True
        if italic and not is_ar:
            r.italic = True
        if strike:
            r.font.strike = True
        if is_ar or force_rtl:
            set_run_font(
                r,
                latin_font,
                size_pt=latin_size_pt,
                color_hex=color_hex,
                arabic_font=ar_font,
                arabic_size_pt=ar_size,
                lang=lang,
                is_rtl=True,
            )
        else:
            set_run_font(
                r,
                latin_font,
                size_pt=latin_size_pt,
                color_hex=color_hex,
                arabic_font=ar_font,
                arabic_size_pt=ar_size,
                lang=lang,
                is_rtl=False,
            )


def apply_paragraph_bidi_if_needed(paragraph, text: str, typo: dict[str, Any]) -> None:
    if typo.get("rtl") or is_predominantly_arabic(text):
        set_paragraph_bidi(paragraph, True)
        if not typo.get("rtl"):
            # Block Arabic inside an LTR document: right-align and give extra breathing room for harakat
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            paragraph.paragraph_format.first_line_indent = Cm(0)
            apply_line_spacing(paragraph.paragraph_format, typo.get("arabic_line_spacing", 1.5))


def apply_typography_overrides(preset: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    """Return a deep copy of preset patched with any CLI line/spacing/paragraph/font/lang overrides."""
    eff = copy.deepcopy(preset)
    typo = eff.setdefault(
        "typography",
        {"lang": "id-ID", "rtl": False, "arabic_font": "Amiri", "arabic_size_pt": 14, "arabic_line_spacing": 1.35, "widow_control": True},
    )
    body = eff["body"]

    if getattr(args, "font", None):
        body["font_name"] = args.font
        for hcfg in eff["headings"].values():
            hcfg["font_name"] = args.font
    if getattr(args, "font_size", None) is not None:
        body["font_size_pt"] = float(args.font_size)
    if getattr(args, "arabic_font", None):
        typo["arabic_font"] = args.arabic_font
        if typo.get("rtl"):
            body["font_name"] = args.arabic_font
            for hcfg in eff["headings"].values():
                hcfg["font_name"] = args.arabic_font
    if getattr(args, "arabic_size", None) is not None:
        typo["arabic_size_pt"] = float(args.arabic_size)
    if getattr(args, "line_spacing", None) is not None:
        body["line_spacing"] = args.line_spacing
    if getattr(args, "space_before", None) is not None:
        body["space_before_pt"] = float(args.space_before)
    if getattr(args, "space_after", None) is not None:
        body["space_after_pt"] = float(args.space_after)
    if getattr(args, "first_line_indent", None) is not None:
        body["first_line_indent_cm"] = float(args.first_line_indent)
    if getattr(args, "hanging_indent", None) is not None:
        body["hanging_indent_cm"] = float(args.hanging_indent)
    if getattr(args, "align", None):
        body["align"] = args.align
    if getattr(args, "lang", None):
        typo["lang"] = args.lang
        if args.lang.lower().startswith("ar"):
            typo["rtl"] = True
    if getattr(args, "rtl", False):
        typo["rtl"] = True
        if not getattr(args, "lang", None):
            typo["lang"] = "ar-SA"
    return eff


def append_word_field(paragraph, instruction: str, placeholder_text: str,
                      font_name: str, size_pt: float, color_hex: str, bold: bool = False) -> None:
    r_begin = paragraph.add_run()
    r_begin._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="begin"/>'))

    r_instr = paragraph.add_run()
    r_instr._r.append(parse_xml(f'<w:instrText {nsdecls("w")} xml:space="preserve"> {instruction} </w:instrText>'))

    r_sep = paragraph.add_run()
    r_sep._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="separate"/>'))

    r_val = paragraph.add_run(placeholder_text)
    r_val.bold = bold
    set_run_font(r_val, font_name, size_pt, color_hex)

    r_end = paragraph.add_run()
    r_end._r.append(parse_xml(f'<w:fldChar {nsdecls("w")} w:fldCharType="end"/>'))


def set_section_page_num_type(section, fmt: str = "decimal", start: int | None = None) -> None:
    sectPr = section._sectPr
    pgNumType = sectPr.find(qn("w:pgNumType"))
    if pgNumType is None:
        pgNumType = OxmlElement("w:pgNumType")
        sectPr.append(pgNumType)
    pgNumType.set(qn("w:fmt"), fmt)
    if start is not None:
        pgNumType.set(qn("w:start"), str(start))
    elif qn("w:start") in pgNumType.attrib:
        del pgNumType.attrib[qn("w:start")]


def enable_doc_setting(doc: Document, tag_name: str) -> None:
    settings_el = doc.settings.element
    if settings_el.find(qn(f"w:{tag_name}")) is None:
        settings_el.append(OxmlElement(f"w:{tag_name}"))


def has_doc_setting(doc: Document, tag_name: str) -> bool:
    return doc.settings.element.find(qn(f"w:{tag_name}")) is not None


def apply_book_doc_settings(doc: Document, preset: dict[str, Any]) -> None:
    if preset.get("mirror_margins"):
        enable_doc_setting(doc, "mirrorMargins")
    if preset.get("odd_even_headers"):
        enable_doc_setting(doc, "evenAndOddHeaders")


def get_section_page_num_info(section) -> dict[str, Any]:
    pgNumType = section._sectPr.find(qn("w:pgNumType"))
    fmt = pgNumType.get(qn("w:fmt")) if pgNumType is not None else "decimal(default)"
    start = pgNumType.get(qn("w:start")) if pgNumType is not None else None
    return {
        "format": fmt or "decimal(default)",
        "start": int(start) if start is not None else None,
        "different_first_page": bool(section.different_first_page_header_footer),
    }


def clear_hf(hf) -> None:
    hf.is_linked_to_previous = False
    for p in list(hf.paragraphs):
        p.text = ""
        p.paragraph_format.first_line_indent = Cm(0)


def place_page_number(hf, align_str: str, font_name: str, size_pt: float, color_hex: str,
                      header_text: str | None = None) -> None:
    p = hf.paragraphs[0] if hf.paragraphs else hf.add_paragraph()
    p.text = ""
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    if header_text and align_str == "right":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_hdr = p.add_run(f"{header_text}   |   ")
        r_hdr.italic = True
        set_run_font(r_hdr, font_name, max(size_pt - 0.5, 8.5), "555555")
    else:
        p.alignment = ALIGN_MAP.get(align_str, WD_ALIGN_PARAGRAPH.CENTER)
    append_word_field(p, "PAGE", "1", font_name, size_pt, color_hex)


def apply_position_spec(section, pos_spec: str, is_first_page: bool,
                        font_name: str, size_pt: float, color_hex: str,
                        header_text: str | None = None) -> None:
    if pos_spec == "none":
        return
    parts = pos_spec.split("_")
    area = parts[0]  # header or footer
    align = parts[1] if len(parts) > 1 else "center"
    if area == "header":
        target = section.first_page_header if is_first_page else section.header
        place_page_number(target, align, font_name, size_pt, color_hex, header_text=header_text)
    else:
        target = section.first_page_footer if is_first_page else section.footer
        place_page_number(target, align, font_name, size_pt, color_hex, header_text=None)


def place_book_running_header(hf, align_str: str, label_text: str | None,
                              font_name: str, size_pt: float, color_hex: str) -> None:
    p = hf.paragraphs[0] if hf.paragraphs else hf.add_paragraph()
    p.text = ""
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    if align_str == "left":
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        append_word_field(p, "PAGE", "2", font_name, size_pt, color_hex)
        if label_text:
            r_lbl = p.add_run(f"   |   {label_text}")
            r_lbl.italic = True
            set_run_font(r_lbl, font_name, max(size_pt - 0.5, 8.5), "555555")
    else:
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if label_text:
            r_lbl = p.add_run(f"{label_text}   |   ")
            r_lbl.italic = True
            set_run_font(r_lbl, font_name, max(size_pt - 0.5, 8.5), "555555")
        append_word_field(p, "PAGE", "3", font_name, size_pt, color_hex)


def configure_section_numbering(section, preset: dict[str, Any], role: str,
                                start_page: int | None = None,
                                header_text: str | None = None,
                                book_title: str | None = None,
                                chapter_title: str | None = None) -> None:
    """
    Configure headers, footers, and w:pgNumType for a section.
    role: 'cover' | 'front_matter' | 'chapter' | 'main'
    """
    pn = preset.get("page_numbering", {})
    body = preset["body"]
    font_name = body["font_name"]
    size_pt = pn.get("font_size_pt", 11)
    color_hex = body["color_hex"]

    clear_hf(section.header)
    clear_hf(section.footer)
    clear_hf(section.first_page_header)
    clear_hf(section.first_page_footer)
    clear_hf(section.even_page_header)
    clear_hf(section.even_page_footer)

    if role == "cover":
        section.different_first_page_header_footer = False
        set_section_page_num_type(section, fmt=pn.get("front_matter_format", "lowerRoman"), start=1)
        return

    if role == "front_matter":
        section.different_first_page_header_footer = False
        set_section_page_num_type(section, fmt=pn.get("front_matter_format", "lowerRoman"), start=start_page)
        apply_position_spec(
            section,
            pn.get("front_matter_position", "footer_center"),
            is_first_page=False,
            font_name=font_name,
            size_pt=size_pt,
            color_hex=color_hex,
        )
        if preset.get("odd_even_headers"):
            place_page_number(section.even_page_footer, "center", font_name, size_pt, color_hex)
        return

    # chapter or main
    set_section_page_num_type(section, fmt=pn.get("main_format", "decimal"), start=start_page)
    mode = pn.get("mode", "simple")
    first_pos = pn.get("chapter_first_page_position", "footer_center")
    body_pos = pn.get("body_page_position", "header_right")

    if mode == "book_print":
        section.different_first_page_header_footer = True
        apply_position_spec(section, first_pos, True, font_name, size_pt, color_hex, header_text=None)
        even_label = book_title or header_text or ""
        odd_label = chapter_title or header_text or even_label
        place_book_running_header(section.even_page_header, "left", even_label, font_name, size_pt, color_hex)
        place_book_running_header(section.header, "right", odd_label, font_name, size_pt, color_hex)
    elif mode == "skripsi_id" or first_pos != body_pos:
        section.different_first_page_header_footer = True
        apply_position_spec(section, first_pos, True, font_name, size_pt, color_hex, header_text=None)
        apply_position_spec(section, body_pos, False, font_name, size_pt, color_hex, header_text=header_text)
    else:
        section.different_first_page_header_footer = False
        apply_position_spec(section, body_pos, False, font_name, size_pt, color_hex, header_text=header_text)


def extract_headings_safe(docx_path: Path) -> list[HeadingRecord]:
    """Extract heading paragraphs from a .docx using style outlineLvl and Heading N names."""
    doc = Document(str(docx_path))
    style_levels: dict[str, int] = {}
    for st in doc.styles:
        pPr = st.element.find(qn("w:pPr"))
        if pPr is not None:
            ol = pPr.find(qn("w:outlineLvl"))
            if ol is not None and ol.get(qn("w:val")) is not None:
                lvl_val = int(ol.get(qn("w:val")))
                if lvl_val < 9:
                    style_levels[st.name] = lvl_val

    results: list[HeadingRecord] = []
    for p in doc.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        sname = p.style.name if p.style else ""
        lvl = style_levels.get(sname)
        if lvl is None:
            m = re.match(r"^Heading\s*(\d+)$", sname, re.IGNORECASE)
            if m:
                lvl = int(m.group(1)) - 1
        if lvl is not None and lvl < 9:
            results.append(HeadingRecord(number=None, text=text, level=lvl, style=sname))
    return results


def is_fake_heading(paragraph) -> bool:
    """Detect short, manual bold/uppercase Normal paragraphs that look like headings."""
    sname = paragraph.style.name if paragraph.style else ""
    if sname.lower().startswith("heading") or sname.lower() in {"toc heading", "title", "subtitle", "caption"}:
        return False
    text = paragraph.text.strip()
    if not text or len(text) > 100 or len(text) < 3:
        return False
    if text.endswith((".", "!", "?", ";", ",")):
        return False
    runs = [r for r in paragraph.runs if r.text.strip()]
    if not runs:
        return False
    all_bold = all(bool(r.bold) for r in runs)
    is_bab = bool(re.match(r"^(BAB\s+[IVXLC0-9]+|LAMPIRAN|DAFTAR\s+)", text, re.IGNORECASE))
    is_numbered_title = bool(re.match(r"^(\d+(\.\d+)*|[A-Z])\.\s+\S+", text))
    return all_bold or is_bab or (text.isupper() and len(text.split()) <= 10) or (all_bold and is_numbered_title)


def get_heading_level(style_name: str) -> int | None:
    m = re.match(r"^Heading\s*(\d+)$", style_name.strip(), re.IGNORECASE)
    return int(m.group(1)) if m else None


def strip_heading_prefix(text: str) -> str:
    cleaned = text.strip()
    # Strip BAB I, Bab 1:, Chapter 1:, Arabic الفصل/المبحث/أولاً prefixes (idempotent)
    cleaned = re.sub(r"^(?:BAB|Chapter|Bab)\s+[IVXLC0-9]+\s*[:\-–—.]?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(?:الفصل|المبحث)\s+\S+\s*[:\-–—.]?\s*", "", cleaned)
    cleaned = re.sub(r"^(?:أولاً|ثانياً|ثالثاً|رابعاً|خامساً|سادساً|سابعاً|ثامناً|تاسعاً|عاشراً)\s*[:\-–—.]?\s*", "", cleaned)
    cleaned = re.sub(r"^(\d+(\.\d+)*\.?|[A-Za-z][.)])\s+", "", cleaned)
    return cleaned.strip()


class NumberingCounter:
    def __init__(self, scheme: str) -> None:
        self.scheme = scheme
        self.c = [0, 0, 0, 0]

    def next_prefix(self, level: int) -> str:
        idx = max(0, min(level - 1, 3))
        self.c[idx] += 1
        for i in range(idx + 1, 4):
            self.c[i] = 0

        if self.scheme == "bab_decimal":
            if idx == 0:
                return f"BAB {to_roman(self.c[0])} "
            if idx == 1:
                return f"{max(self.c[0], 1)}.{self.c[1]} "
            if idx == 2:
                return f"{max(self.c[0], 1)}.{max(self.c[1], 1)}.{self.c[2]} "
            letter = chr(ord("a") + ((self.c[3] - 1) % 26))
            return f"{letter}. "

        if self.scheme == "alpha_decimal":
            if idx == 0:
                letter = chr(ord("A") + ((self.c[0] - 1) % 26))
                return f"{letter}. "
            if idx == 1:
                return f"{self.c[1]}. "
            if idx == 2:
                letter = chr(ord("a") + ((self.c[2] - 1) % 26))
                return f"{letter}. "
            return f"{self.c[3]}) "

        if self.scheme == "chapter_simple":
            if idx == 0:
                return f"Bab {self.c[0]}: "
            if idx == 1:
                return f"{max(self.c[0], 1)}.{self.c[1]} "
            return ""

        if self.scheme == "chapter_en":
            if idx == 0:
                return f"Chapter {self.c[0]}: "
            if idx == 1:
                return f"{max(self.c[0], 1)}.{self.c[1]} "
            if idx == 2:
                return f"{max(self.c[0], 1)}.{max(self.c[1], 1)}.{self.c[2]} "
            return ""

        if self.scheme == "arabic_academic":
            if idx == 0:
                ord_w = ARABIC_ORDINALS_MASC[self.c[0] - 1] if self.c[0] <= len(ARABIC_ORDINALS_MASC) else str(self.c[0])
                return f"الفصل {ord_w}: "
            if idx == 1:
                ord_w = ARABIC_ORDINALS_MASC[self.c[1] - 1] if self.c[1] <= len(ARABIC_ORDINALS_MASC) else str(self.c[1])
                return f"المبحث {ord_w}: "
            if idx == 2:
                adv = ARABIC_ADVERBS[self.c[2] - 1] if self.c[2] <= len(ARABIC_ADVERBS) else str(self.c[2])
                return f"{adv}: "
            return f"{self.c[3]}. "

        nums = [max(self.c[i], 1) for i in range(idx + 1)]
        if idx == 0:
            return f"{nums[0]}. "
        return ".".join(str(n) for n in nums) + " "


def apply_page_layout_section(sec, paper: str, margins_cm: dict[str, float],
                              gutter_cm: float = 0.0, rtl: bool = False) -> None:
    paper_key = paper.upper()
    if paper_key not in PAPER_SIZES_CM:
        raise ValueError(f"Unsupported paper '{paper}'. Choose from: {', '.join(PAPER_SIZES_CM)}")
    width_cm, height_cm = PAPER_SIZES_CM[paper_key]
    sec.page_width = Cm(width_cm)
    sec.page_height = Cm(height_cm)
    sec.top_margin = Cm(margins_cm["top"])
    sec.left_margin = Cm(margins_cm["left"])
    sec.bottom_margin = Cm(margins_cm["bottom"])
    sec.right_margin = Cm(margins_cm["right"])
    sec.gutter = Cm(gutter_cm)
    if rtl:
        set_section_bidi(sec, True)


def apply_page_layout(doc: Document, paper: str, margins_cm: dict[str, float],
                      gutter_cm: float = 0.0, rtl: bool = False) -> None:
    for sec in doc.sections:
        apply_page_layout_section(sec, paper, margins_cm, gutter_cm=gutter_cm, rtl=rtl)


def apply_styles_from_preset(doc: Document, preset: dict[str, Any], disable_page_break: bool = False) -> None:
    body = preset["body"]
    typo = preset.get("typography", {})
    ar_font = typo.get("arabic_font", "Amiri")
    ar_size = float(typo.get("arabic_size_pt", body["font_size_pt"] + 2))
    lang = typo.get("lang", "id-ID")
    rtl = bool(typo.get("rtl", False))

    normal = doc.styles["Normal"]
    apply_style_font(
        normal,
        font_name=body["font_name"],
        size_pt=body["font_size_pt"],
        color_hex=body["color_hex"],
        arabic_font=ar_font,
        arabic_size_pt=ar_size,
        lang=lang,
        rtl=rtl,
    )
    apply_line_spacing(normal.paragraph_format, body["line_spacing"])
    normal.paragraph_format.alignment = ALIGN_MAP[body["align"]]
    normal.paragraph_format.space_before = Pt(body["space_before_pt"])
    normal.paragraph_format.space_after = Pt(body["space_after_pt"])
    normal.paragraph_format.widow_control = bool(typo.get("widow_control", True))

    hanging_cm = float(body.get("hanging_indent_cm", 0) or 0)
    if hanging_cm > 0:
        normal.paragraph_format.left_indent = Cm(hanging_cm)
        normal.paragraph_format.first_line_indent = Cm(-hanging_cm)
    elif body.get("first_line_indent_cm", 0) > 0:
        normal.paragraph_format.first_line_indent = Cm(body["first_line_indent_cm"])
    else:
        normal.paragraph_format.first_line_indent = Cm(0)

    if rtl:
        pPr = normal.element.get_or_add_pPr()
        if pPr.find(qn("w:bidi")) is None:
            pPr.append(OxmlElement("w:bidi"))

    if "Caption" in doc.styles:
        cap = preset.get("captions", {})
        cap_style = doc.styles["Caption"]
        apply_style_font(
            cap_style,
            font_name=body["font_name"],
            size_pt=cap.get("font_size_pt", 10.5),
            color_hex=body["color_hex"],
            bold=False,
            italic=False,
            arabic_font=ar_font,
            arabic_size_pt=cap.get("font_size_pt", 10.5) + (0 if rtl else 1.5),
            lang=lang,
            rtl=rtl,
        )
        cap_style.paragraph_format.first_line_indent = Cm(0)

    for lvl_str, cfg in preset["headings"].items():
        style_name = f"Heading {lvl_str}"
        if style_name not in doc.styles:
            continue
        st = doc.styles[style_name]
        h_ar_size = cfg["font_size_pt"] if rtl else cfg["font_size_pt"] + 2
        apply_style_font(
            st,
            font_name=cfg["font_name"],
            size_pt=cfg["font_size_pt"],
            color_hex=cfg["color_hex"],
            bold=cfg["bold"],
            italic=cfg["italic"],
            arabic_font=ar_font,
            arabic_size_pt=h_ar_size,
            lang=lang,
            rtl=rtl,
        )
        pf = st.paragraph_format
        pf.alignment = ALIGN_MAP[cfg["align"]]
        apply_line_spacing(pf, cfg["line_spacing"])
        pf.space_before = Pt(cfg["space_before_pt"])
        pf.space_after = Pt(cfg["space_after_pt"])
        pf.first_line_indent = Cm(0)
        pf.keep_with_next = bool(cfg.get("keep_with_next", True))
        pf.page_break_before = False if disable_page_break else bool(cfg.get("page_break_before", False))
        if rtl:
            pPr = st.element.get_or_add_pPr()
            if pPr.find(qn("w:bidi")) is None:
                pPr.append(OxmlElement("w:bidi"))


def add_list_field_page(doc: Document, title: str, field_instr: str,
                        font_name: str, size_pt: float, color_hex: str,
                        add_trailing_break: bool = True) -> None:
    toc_style = "TOC Heading" if "TOC Heading" in doc.styles else "Title"
    p_title = doc.add_paragraph(style=toc_style)
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.first_line_indent = Cm(0)
    p_title.paragraph_format.space_after = Pt(12)
    r_t = p_title.add_run(title)
    r_t.bold = True
    set_run_font(r_t, font_name, max(size_pt, 12), color_hex)

    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Cm(0)
    append_word_field(p, field_instr, f"[Press Ctrl+A then F9 in MS Word to update {title}]", font_name, size_pt, "666666")
    if has_arabic(title):
        mark_paragraph_rtl(p_title)
        mark_paragraph_rtl(p)
    if add_trailing_break:
        doc.add_page_break()


def add_caption_paragraph(doc: Document, label: str, text: str,
                          chapter_num: int, seq_num: int, preset: dict[str, Any],
                          keep_with_next: bool = False):
    cap = preset.get("captions", {})
    body = preset["body"]
    font_name = body["font_name"]
    size_pt = cap.get("font_size_pt", 10.5)
    color_hex = body["color_hex"]
    bold_label = bool(cap.get("bold_label", True))
    include_ch = bool(cap.get("include_chapter", False))

    style_name = "Caption" if "Caption" in doc.styles else "Normal"
    p = doc.add_paragraph(style=style_name)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = keep_with_next

    prefix = f"{label} {max(chapter_num, 1)}." if include_ch else f"{label} "
    r_lbl = p.add_run(prefix)
    r_lbl.bold = bold_label
    set_run_font(r_lbl, font_name, size_pt, color_hex)

    append_word_field(p, f"SEQ {label} \\* ARABIC", str(seq_num), font_name, size_pt, color_hex, bold=bold_label)

    sep_text = f". {text}" if not text.startswith(".") else f" {text}"
    add_bidi_text_runs(p, sep_text, font_name, size_pt, color_hex, typo=preset.get("typography", {}), bold=False)
    if has_arabic(label):
        mark_paragraph_rtl(p)
    return p


def style_table(table, style_mode: str, body: dict[str, Any], printable_width_cm: float) -> None:
    font_name = body["font_name"]
    size_pt = max(body["font_size_pt"] - 1, 9.5)
    color_hex = body["color_hex"]

    tblPr = table._tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.append(tblW)
    tblW.set(qn("w:w"), str(int(printable_width_cm * 567)))
    tblW.set(qn("w:type"), "dxa")

    existing_borders = tblPr.find(qn("w:tblBorders"))
    if existing_borders is not None:
        tblPr.remove(existing_borders)

    if style_mode == "academic_open":
        borders_xml = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
            '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="000000"/>'
            '<w:left w:val="none"/><w:right w:val="none"/>'
            '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
            "</w:tblBorders>"
        )
    else:  # grid_modern
        borders_xml = parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="6" w:space="0" w:color="BFBFBF"/>'
            '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="BFBFBF"/>'
            '<w:left w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
            '<w:right w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
            '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="D9D9D9"/>'
            '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="D9D9D9"/>'
            "</w:tblBorders>"
        )
    tblPr.append(borders_xml)

    for row_idx, row in enumerate(table.rows):
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        if row_idx == 0 and trPr.find(qn("w:tblHeader")) is None:
            trPr.append(OxmlElement("w:tblHeader"))

        for cell in row.cells:
            tcPr = cell._tc.get_or_add_tcPr()
            if row_idx == 0:
                if style_mode == "academic_open":
                    tcBorders = tcPr.find(qn("w:tcBorders"))
                    if tcBorders is not None:
                        tcPr.remove(tcBorders)
                    tcPr.append(
                        parse_xml(
                            f'<w:tcBorders {nsdecls("w")}>'
                            '<w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
                            "</w:tcBorders>"
                        )
                    )
                else:
                    shd = tcPr.find(qn("w:shd"))
                    if shd is not None:
                        tcPr.remove(shd)
                    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="D9E2F3"/>'))

            for p in cell.paragraphs:
                p.paragraph_format.first_line_indent = Cm(0)
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.0
                for r in p.runs:
                    if row_idx == 0:
                        r.bold = True
                        set_run_font(r, font_name, size_pt, "1F4E79" if style_mode == "grid_modern" else color_hex)
                    else:
                        set_run_font(r, font_name, size_pt, color_hex)



W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
FOOTNOTE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"
FOOTNOTE_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
BIB_HEADING_PREFIXES = ("daftar pustaka", "references", "bibliography")
# Arabic needs whole-heading matching: "المراجع" is also the start of "المراجعة" (review).
ARABIC_BIB_HEADING_RE = re.compile(
    r"^(?:(?:قائمة|ثبت|فهرس)\s+)?(?:المصادر|المراجع)(?:\s+و\s*(?:المصادر|المراجع))?\s*(?:[:(\-–—].*)?$"
)
ARABIC_MARKS_RE = re.compile(r"[\u0640\u064b-\u0652]")
NOTES_HEADING_PREFIXES = ("catatan kaki", "footnotes", "endnotes", "notes")
FN_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:\s*(.+)$")
CALLOUT_RE = re.compile(r"^>\s*\[!(NOTE|TIP|IMPORTANT|WARNING)\]\s*(.*)$", re.IGNORECASE)
FN_REF_RE = re.compile(r"\[\^([^\]]+)\]")
_ACTIVE_FN_CTX: dict[str, Any] | None = None


def is_bib_heading(heading_text: str) -> bool:
    clean = strip_heading_prefix(heading_text).strip().lower()
    return clean.startswith(BIB_HEADING_PREFIXES) or bool(ARABIC_BIB_HEADING_RE.match(ARABIC_MARKS_RE.sub("", clean)))


def is_notes_heading(heading_text: str) -> bool:
    clean = strip_heading_prefix(heading_text).strip().lower()
    return clean.startswith(NOTES_HEADING_PREFIXES)


def extract_markdown_footnotes(lines: list[str]) -> tuple[list[str], dict[str, str]]:
    """Strip [^id]: definition lines and now-empty Catatan Kaki headings."""
    defs: dict[str, str] = {}
    raw_kept: list[str] = []
    for line in lines:
        m = FN_DEF_RE.match(line.strip())
        if m:
            defs[m.group(1).strip()] = m.group(2).strip()
            continue
        raw_kept.append(line)

    # Drop headings that belonged only to footnote definitions (when followed by blank/hr/heading/EOF)
    cleaned: list[str] = []
    i = 0
    while i < len(raw_kept):
        s = raw_kept[i].strip()
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", s)
        if m_h and defs and is_notes_heading(m_h.group(2)):
            # Check if next non-empty line is another heading, ---, or EOF
            j = i + 1
            while j < len(raw_kept) and not raw_kept[j].strip():
                j += 1
            if j >= len(raw_kept) or raw_kept[j].strip() == "---" or re.match(r"^#{1,6}\s+", raw_kept[j].strip()):
                i += 1
                continue
        cleaned.append(raw_kept[i])
        i += 1

    # Collapse redundant --- separators
    out: list[str] = []
    for line in cleaned:
        s = line.strip()
        if s == "---" and out:
            prev_nonempty = next((x.strip() for x in reversed(out) if x.strip()), "")
            if prev_nonempty == "---":
                continue
        out.append(line)
    return out, defs


def make_footnote_ref_run(footnote_id: int, font_name: str, size_pt: float) -> etree._Element:
    r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rFonts.set(qn(attr), font_name)
    rPr.append(rFonts)
    sz_val = str(int(round(size_pt * 2)))
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), sz_val)
    szCs = OxmlElement("w:szCs")
    szCs.set(qn("w:val"), sz_val)
    rPr.append(sz)
    rPr.append(szCs)
    vert = OxmlElement("w:vertAlign")
    vert.set(qn("w:val"), "superscript")
    rPr.append(vert)
    r.append(rPr)
    fn_ref = OxmlElement("w:footnoteReference")
    fn_ref.set(qn("w:id"), str(footnote_id))
    r.append(fn_ref)
    return r


def _append_xml_styled_text(
    p_el: etree._Element,
    text: str,
    font_name: str,
    size_pt: float,
    color_hex: str = "111111",
    typo: dict[str, Any] | None = None,
) -> None:
    """Append markdown-formatted (**bold**, *italic*, ***both***, `code`) + Auto-BiDi runs to an lxml w:p element."""
    token_re = re.compile(r"(`[^`]+`|\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|\*[^*]+\*)")
    pos = 0
    ar_font = (typo or {}).get("arabic_font_name") or font_name

    def _emit_segment(seg: str, bold: bool = False, italic: bool = False, code: bool = False) -> None:
        if not seg:
            return
        for chunk, is_ar in split_bidi_segments(seg):
            if not chunk:
                continue
            r = etree.SubElement(p_el, qn("w:r"))
            rPr = etree.SubElement(r, qn("w:rPr"))
            rFonts = etree.SubElement(rPr, qn("w:rFonts"))
            chosen_font = "Consolas" if code else (ar_font if is_ar else font_name)
            for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
                rFonts.set(qn(attr), "Consolas" if code else font_name)
            rFonts.set(qn("w:cs"), chosen_font)
            if bold:
                etree.SubElement(rPr, qn("w:b"))
                if is_ar:
                    etree.SubElement(rPr, qn("w:bCs"))
            if italic:
                etree.SubElement(rPr, qn("w:i"))
                if is_ar:
                    etree.SubElement(rPr, qn("w:iCs"))
            if color_hex:
                col = etree.SubElement(rPr, qn("w:color"))
                col.set(qn("w:val"), color_hex)
            sz_pt = max(size_pt - 0.5, 8.0) if code else size_pt
            sz_val = str(int(round(sz_pt * 2)))
            sz = etree.SubElement(rPr, qn("w:sz"))
            sz.set(qn("w:val"), sz_val)
            szCs = etree.SubElement(rPr, qn("w:szCs"))
            szCs.set(qn("w:val"), sz_val)
            if is_ar:
                etree.SubElement(rPr, qn("w:rtl"))
            t = etree.SubElement(r, qn("w:t"))
            t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            t.text = chunk

    for m in token_re.finditer(text):
        if m.start() > pos:
            _emit_segment(text[pos:m.start()])
        tok = m.group(0)
        if tok.startswith("`"):
            _emit_segment(tok[1:-1], code=True)
        elif tok.startswith("***"):
            _emit_segment(tok[3:-3], bold=True, italic=True)
        elif tok.startswith("**"):
            _emit_segment(tok[2:-2], bold=True)
        elif tok.startswith("*"):
            _emit_segment(tok[1:-1], italic=True)
        pos = m.end()
    if pos < len(text):
        _emit_segment(text[pos:])


def build_footnotes_xml(
    notes: list[tuple[int, str]],
    font_name: str,
    size_pt: float = 9.0,
    typo: dict[str, Any] | None = None,
) -> bytes:
    root = etree.Element(
        qn("w:footnotes"),
        nsmap={
            "w": W_NS,
            "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        },
    )
    for sep_id, sep_type, tag_name in [
        ("-1", "separator", "w:separator"),
        ("0", "continuationSeparator", "w:continuationSeparator"),
    ]:
        fn = etree.SubElement(root, qn("w:footnote"))
        fn.set(qn("w:type"), sep_type)
        fn.set(qn("w:id"), sep_id)
        p = etree.SubElement(fn, qn("w:p"))
        r = etree.SubElement(p, qn("w:r"))
        etree.SubElement(r, qn(tag_name))

    for fid, md_text in notes:
        fn = etree.SubElement(root, qn("w:footnote"))
        fn.set(qn("w:id"), str(fid))
        p = etree.SubElement(fn, qn("w:p"))
        pPr = etree.SubElement(p, qn("w:pPr"))
        spacing = etree.SubElement(pPr, qn("w:spacing"))
        spacing.set(qn("w:after"), "0")
        spacing.set(qn("w:line"), "240")
        spacing.set(qn("w:lineRule"), "auto")

        # Native superscript footnote number mark
        r_mark = etree.SubElement(p, qn("w:r"))
        rPr = etree.SubElement(r_mark, qn("w:rPr"))
        rFonts = etree.SubElement(rPr, qn("w:rFonts"))
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rFonts.set(qn(attr), font_name)
        sz_val = str(int(round(size_pt * 2)))
        sz = etree.SubElement(rPr, qn("w:sz"))
        sz.set(qn("w:val"), sz_val)
        szCs = etree.SubElement(rPr, qn("w:szCs"))
        szCs.set(qn("w:val"), sz_val)
        vert = etree.SubElement(rPr, qn("w:vertAlign"))
        vert.set(qn("w:val"), "superscript")
        etree.SubElement(r_mark, qn("w:footnoteRef"))

        _append_xml_styled_text(p, " " + md_text, font_name, size_pt, color_hex="111111", typo=typo)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def attach_footnotes_part(doc: Document, footnotes_xml: bytes) -> None:
    doc_part = doc.part
    for rel in list(doc_part.rels.values()):
        if rel.reltype == FOOTNOTE_REL_TYPE:
            rel.target_part._blob = footnotes_xml
            return
    part = Part(
        PackURI("/word/footnotes.xml"),
        FOOTNOTE_CONTENT_TYPE,
        footnotes_xml,
        doc_part.package,
    )
    doc_part.relate_to(part, FOOTNOTE_REL_TYPE)


def count_words(text: str) -> int:
    return len(re.findall(r"\S+", text))


def _strip_md_for_wordcount(text: str) -> str:
    s = text.strip()
    if s == "---":
        return ""
    s = re.sub(r"^#{1,6}\s+", "", s)
    s = re.sub(r"^>\s*", "", s)
    s = re.sub(r"^[-*+]\s+", "", s)
    s = re.sub(r"^\d+\.\s+", "", s)
    s = FN_REF_RE.sub("", s)
    s = s.replace("`", "").replace("~~", "")
    s = re.sub(r"\*+", "", s)
    return s


def verify_sitaka_word(
    md_path: Path,
    docx_path: Path,
    injected_words: int = 0,
    strict: bool = True,
    body_range: tuple[int, int | None] = (0, None),
) -> dict[str, Any]:
    """Strict post-export verification gate: lossless words, tables, raw markers, footnotes.xml, headings, BiDi, bib.

    body_range is the paragraph slice converted from Markdown; preset front/back matter lies outside it.
    injected_words is the net number of words the preset added inside that slice (numbering, labels, author block).
    """
    raw_lines = md_path.read_text(encoding="utf-8").splitlines()
    clean_lines, fn_defs = extract_markdown_footnotes(raw_lines)

    # Count MD content words (body + tables + footnote definitions) & table blocks
    md_chunks: list[str] = []
    md_table_count = 0
    callout_count = 0
    in_tbl = False
    in_code = False
    for line in clean_lines:
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            md_chunks.append(s)
            continue
        if s.startswith("|") and s.endswith("|"):
            if not in_tbl:
                md_table_count += 1
                in_tbl = True
            if re.match(r"^\|[\s:\-|]+\|$", s):
                continue
            cells = [_strip_md_for_wordcount(c) for c in s.strip("|").split("|")]
            md_chunks.append(" ".join(cells))
            continue
        in_tbl = False
        if not s or s == "---" or s.startswith("<!--"):
            continue
        if CALLOUT_RE.match(s):
            callout_count += 1
        md_chunks.append(_strip_md_for_wordcount(s))

    # Add footnote definition words
    for def_txt in fn_defs.values():
        md_chunks.append(_strip_md_for_wordcount(def_txt))

    md_words = len(re.findall(r"\S+", "\n".join(md_chunks)))

    # Inspect DOCX paragraphs, tables, XML footnotes, heading audit, BiDi, and bib hanging indent
    doc = Document(str(docx_path))
    body_paragraphs = doc.paragraphs[slice(*body_range)]
    docx_chunks: list[str] = []
    for p in body_paragraphs:
        if p.text.strip():
            docx_chunks.append(p.text.strip())
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                if cell.text.strip():
                    docx_chunks.append(cell.text.strip())

    # Extract footnote text & counts from zip XML
    fn_xml_count = 0
    fn_ref_count = 0
    fn_words = 0
    with zipfile.ZipFile(docx_path) as zf:
        if "word/footnotes.xml" in zf.namelist():
            fn_root = etree.fromstring(zf.read("word/footnotes.xml"))
            for fn_el in fn_root.findall(qn("w:footnote")):
                ftype = fn_el.get(qn("w:type"))
                if ftype in ("separator", "continuationSeparator"):
                    continue
                fn_xml_count += 1
                ftext = "".join(fn_el.itertext()).strip()
                if ftext:
                    fn_words += len(re.findall(r"\S+", ftext))
        doc_root = etree.fromstring(zf.read("word/document.xml"))
        fn_ref_count = len(doc_root.findall(".//" + qn("w:footnoteReference")))

    docx_full = "\n".join(docx_chunks)
    docx_body_words = len(re.findall(r"\S+", docx_full)) - injected_words
    docx_total_content_words = docx_body_words + fn_words
    docx_table_count = len(doc.tables) - callout_count  # callout boxes render as one-cell tables

    raw_bold_hash = len(re.findall(r"(\*\*|##)", docx_full))
    raw_fn_markers = len(FN_REF_RE.findall(docx_full))
    raw_underscore_md = len(re.findall(r"(?<!\w)_[^_\s][^_]*_(?!\w)", docx_full))
    raw_markers = raw_bold_hash + raw_fn_markers + raw_underscore_md

    # Heading audit (inline using get_heading_level + is_fake_heading)
    skipped_levels = 0
    empty_headings = 0
    prev_level = 0
    author_line = (doc.core_properties.author or "").strip().lower()
    fake_headings = []
    for p in doc.paragraphs:
        lvl = get_heading_level(p.style.name if p.style else "")
        pt = p.text.strip()
        if lvl is not None:
            if not pt:
                empty_headings += 1
            if prev_level and lvl > prev_level + 1:
                skipped_levels += 1
            prev_level = lvl
        elif is_fake_heading(p):
            if author_line and pt.lower() == author_line:
                continue
            if re.match(r"^(Table|Tabel|Figure|Gambar)\s+\d+[\.\:\-–—]", pt, flags=re.IGNORECASE):
                continue
            fake_headings.append(pt)
    audit = {
        "skipped_levels": skipped_levels,
        "empty_headings": empty_headings,
        "fake_headings": fake_headings,
    }

    # Arabic BiDi check
    ar_paras = 0
    ar_bidi_ok = 0
    for p in doc.paragraphs:
        if has_arabic(p.text):
            ar_paras += 1
            p_xml = p._p.xml
            if "w:bidi" in p_xml or "w:rtl" in p_xml:
                ar_bidi_ok += 1

    # Bibliography hanging-indent check
    in_bib = False
    bib_entries = 0
    bib_hanging_ok = 0
    for p in body_paragraphs:
        t = p.text.strip()
        if not t:
            continue
        lvl = get_heading_level(p.style.name if p.style else "")
        if lvl == 1 or lvl == 2:
            if is_bib_heading(t):
                in_bib = True
                continue
            if in_bib:
                in_bib = False
        if in_bib:
            bib_entries += 1
            li = p.paragraph_format.left_indent
            fi = p.paragraph_format.first_line_indent
            if li and fi and li.cm >= 0.5 and fi.cm <= -0.5:
                bib_hanging_ok += 1

    # Checks
    word_diff = abs(md_words - docx_total_content_words)
    checks = {
        "tables_match": md_table_count == docx_table_count,
        "raw_markers_zero": raw_markers == 0,
        "footnotes_synced": (fn_xml_count == fn_ref_count) and (fn_xml_count == len(fn_defs) if fn_defs else True),
        "headings_clean": (audit["skipped_levels"] == 0 and audit["empty_headings"] == 0 and len(audit["fake_headings"]) == 0),
        "arabic_bidi_ok": (ar_paras == ar_bidi_ok),
        "bib_hanging_ok": (bib_entries == bib_hanging_ok),
        "words_preserved": word_diff <= (5 if fn_defs else 2),
    }
    passed = all(checks.values())

    report = {
        "md_words": md_words,
        "docx_body_words": docx_body_words,
        "docx_footnote_words": fn_words,
        "docx_total_content_words": docx_total_content_words,
        "injected_words": injected_words,
        "md_tables": md_table_count,
        "docx_tables": docx_table_count,
        "raw_markers": raw_markers,
        "raw_bold_hash": raw_bold_hash,
        "raw_fn_markers": raw_fn_markers,
        "raw_underscore_md": raw_underscore_md,
        "md_footnote_defs": len(fn_defs),
        "xml_footnotes": fn_xml_count,
        "xml_footnote_refs": fn_ref_count,
        "skipped_levels": audit["skipped_levels"],
        "empty_headings": audit["empty_headings"],
        "fake_headings": len(audit["fake_headings"]),
        "arabic_paras": ar_paras,
        "arabic_bidi_ok": ar_bidi_ok,
        "bib_entries": bib_entries,
        "bib_hanging_ok": bib_hanging_ok,
        "checks": checks,
        "passed": passed,
    }

    print("=== Sitaka Word Strict Verification Gate ===")
    print(f"Words (MD / DOCX body+fn) : {md_words} / {docx_total_content_words} (body={docx_body_words}, fn={fn_words}, author/injected={injected_words}, diff={word_diff})")
    print(f"Tables (MD / DOCX)        : {md_table_count} / {docx_table_count}")
    print(f"Raw markers left          : {raw_markers} (**/##={raw_bold_hash}, [^N]={raw_fn_markers}, _x_={raw_underscore_md})")
    print(f"Footnotes (MD/XML/refs)   : {len(fn_defs)} / {fn_xml_count} / {fn_ref_count}")
    print(f"Headings (skip/empty/fake): {audit['skipped_levels']} / {audit['empty_headings']} / {len(audit['fake_headings'])}")
    print(f"Arabic BiDi (ok/total)    : {ar_bidi_ok} / {ar_paras}")
    print(f"Bib hanging (ok/total)    : {bib_hanging_ok} / {bib_entries}")
    print(f"Verification gate         : {'PASS' if passed else 'FAIL'}")
    if not passed and strict:
        failed_keys = [k for k, v in checks.items() if not v]
        print(f"Failed checks             : {', '.join(failed_keys)}", file=sys.stderr)
    return report


def add_inline_markdown_runs(paragraph, text: str, font_name: str, size_pt: float, color_hex: str,
                             typo: dict[str, Any] | None = None) -> None:
    """Toggle-state inline parser for nested ***bold+italic***, **bold**, *italic*, ~~strike~~, `code`, [^fn] + Auto-BiDi."""
    bold = False
    italic = False
    strike = False
    buf: list[str] = []
    i = 0
    n = len(text)

    def flush() -> None:
        if buf:
            add_bidi_text_runs(
                paragraph,
                "".join(buf),
                font_name,
                size_pt,
                color_hex,
                typo=typo,
                bold=bold,
                italic=italic,
                strike=strike,
            )
            buf.clear()

    while i < n:
        if text[i : i + 2] == "[^" and _ACTIVE_FN_CTX is not None:
            close_idx = text.find("]", i + 2)
            if close_idx != -1:
                key = text[i + 2 : close_idx].strip()
                defs = _ACTIVE_FN_CTX["defs"]
                if key in defs:
                    flush()
                    id_map = _ACTIVE_FN_CTX["id_map"]
                    if key not in id_map:
                        fid = _ACTIVE_FN_CTX["next_id"]
                        id_map[key] = fid
                        _ACTIVE_FN_CTX["next_id"] += 1
                        _ACTIVE_FN_CTX["ordered"].append((fid, defs[key]))
                    else:
                        fid = id_map[key]
                    paragraph._p.append(make_footnote_ref_run(fid, font_name, size_pt))
                    i = close_idx + 1
                    continue
        if text[i] == "`":
            end_bt = text.find("`", i + 1)
            if end_bt != -1:
                flush()
                r = paragraph.add_run(text[i + 1 : end_bt])
                set_run_font(r, "Consolas", max(size_pt - 1, 9), color_hex)
                i = end_bt + 1
                continue
        if text[i : i + 3] == "***":
            flush()
            bold = not bold
            italic = not italic
            i += 3
        elif text[i : i + 2] == "**":
            flush()
            bold = not bold
            i += 2
        elif text[i : i + 2] == "~~":
            flush()
            strike = not strike
            i += 2
        elif text[i] == "*":
            flush()
            italic = not italic
            i += 1
        else:
            buf.append(text[i])
            i += 1
    flush()
    if typo:
        apply_paragraph_bidi_if_needed(paragraph, text, typo)


def add_callout_box(doc: Document, alert_type: str, lines: list[str],
                    body: dict[str, Any], printable_width_cm: float,
                    typo: dict[str, Any] | None = None) -> None:
    title_lbl, accent_hex, fill_hex = CALLOUT_STYLES.get(alert_type.upper(), CALLOUT_STYLES["NOTE"])
    font_name = body["font_name"]
    size_pt = max(body["font_size_pt"] - 0.5, 9.5)
    color_hex = body["color_hex"]

    tbl = doc.add_table(rows=1, cols=1)
    tblPr = tbl._tbl.tblPr
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(int(printable_width_cm * 567)))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)

    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            '<w:top w:val="none"/><w:bottom w:val="none"/><w:right w:val="none"/>'
            f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{accent_hex}"/>'
            '<w:insideH w:val="none"/><w:insideV w:val="none"/>'
            "</w:tblBorders>"
        )
    )
    trPr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))

    cell = tbl.rows[0].cells[0]
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))
    tcPr.append(
        parse_xml(
            f'<w:tcMar {nsdecls("w")}>'
            '<w:top w:w="120" w:type="dxa"/><w:bottom w:w="120" w:type="dxa"/>'
            '<w:left w:w="180" w:type="dxa"/><w:right w:w="160" w:type="dxa"/>'
            "</w:tcMar>"
        )
    )

    p0 = cell.paragraphs[0]
    p0.text = ""
    p0.paragraph_format.first_line_indent = Cm(0)
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(4)
    r_title = p0.add_run(title_lbl.upper())
    r_title.bold = True
    set_run_font(r_title, font_name, size_pt, accent_hex)

    for ln in lines:
        p = cell.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.15
        add_inline_markdown_runs(p, ln, font_name, size_pt, color_hex, typo=typo)

    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(0)
    p_sp.paragraph_format.space_after = Pt(4)


def add_scene_break(doc: Document, body: dict[str, Any]) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(12)
    r = p.add_run("*  *  *")
    set_run_font(r, body["font_name"], body["font_size_pt"], body["color_hex"])


def add_book_scaffold(doc: Document, preset: dict[str, Any], paper: str,
                      margins: dict[str, float], gutter_cm: float,
                      book_title: str, book_author: str) -> None:
    """Create Cover + Copyright/ISBN-KDT section (no page num) and lowerRoman Front-Matter section."""
    body = preset["body"]
    cap = preset.get("captions", {})
    typo = preset.get("typography", {})
    rtl = bool(typo.get("rtl", False))
    lang = typo.get("lang", "id-ID")
    font_name = body["font_name"]
    size_pt = body["font_size_pt"]
    color_hex = body["color_hex"]

    # Section 1: Title Page + Verso (Copyright / ISBN / KDT)
    configure_section_numbering(doc.sections[0], preset, role="cover")
    if rtl:
        set_section_bidi(doc.sections[0], True)
    p_t = doc.add_paragraph(style="Title" if "Title" in doc.styles else "Normal")
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t.paragraph_format.first_line_indent = Cm(0)
    p_t.paragraph_format.space_before = Pt(90)
    p_t.paragraph_format.space_after = Pt(18)
    if rtl:
        set_paragraph_bidi(p_t, True)
    r_t = p_t.add_run(book_title)
    r_t.bold = True
    set_run_font(r_t, font_name, 22, color_hex, arabic_font=typo.get("arabic_font"), arabic_size_pt=24, lang=lang, is_rtl=rtl)

    p_a = doc.add_paragraph(style="Subtitle" if "Subtitle" in doc.styles else "Normal")
    p_a.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_a.paragraph_format.first_line_indent = Cm(0)
    p_a.paragraph_format.space_before = Pt(12)
    if rtl:
        set_paragraph_bidi(p_a, True)
    r_a = p_a.add_run(book_author)
    set_run_font(r_a, font_name, 13, "444444", arabic_font=typo.get("arabic_font"), arabic_size_pt=15, lang=lang, is_rtl=rtl)

    doc.add_page_break()

    # Copyright / ISBN-KDT verso page
    if rtl:
        verso_lines = [
            book_title,
            f"المؤلف: {book_author}",
            "",
            "جميع الحقوق محفوظة © 2026.",
            "ردمك (ISBN): [978-xxx-xxxx-xx-x]",
            "الطبعة الأولى، 2026",
        ]
        preface_title = "مقدمة"
        preface_body = "[اكتب مقدمة الكتاب هنا.]"
    elif lang.lower().startswith("en"):
        verso_lines = [
            book_title,
            f"Author: {book_author}",
            "",
            "Copyright © 2026 by the Author. All rights reserved.",
            "ISBN: [978-xxx-xxxx-xx-x]",
            "First Edition, 2026",
        ]
        preface_title = "PREFACE"
        preface_body = "[Write the preface of the book here.]"
    else:
        verso_lines = [
            book_title,
            f"Penulis: {book_author}",
            "",
            "Hak Cipta © 2026 pada Penulis. Hak cipta dilindungi undang-undang.",
            "Dilarang memperbanyak sebagian atau seluruh isi buku ini tanpa izin tertulis dari penerbit.",
            "",
            "Katalog Dalam Terbitan (KDT) / ISBN:",
            "ISBN: [978-xxx-xxxx-xx-x]",
            "Cetakan Pertama, 2026",
            "Penerbit: [Nama Penerbit]",
        ]
        preface_title = "KATA PENGANTAR"
        preface_body = "[Tuliskan Kata Pengantar buku di sini.]"

    for idx, vline in enumerate(verso_lines):
        v_style = ("Subtitle" if "Subtitle" in doc.styles else "Normal") if idx == 0 else "Normal"
        pv = doc.add_paragraph(style=v_style)
        pv.alignment = WD_ALIGN_PARAGRAPH.RIGHT if rtl else WD_ALIGN_PARAGRAPH.LEFT
        pv.paragraph_format.first_line_indent = Cm(0)
        pv.paragraph_format.space_before = Pt(120 if idx == 0 else 0)
        pv.paragraph_format.space_after = Pt(3)
        pv.paragraph_format.line_spacing = 1.15
        if rtl:
            set_paragraph_bidi(pv, True)
        rv = pv.add_run(vline)
        if idx == 0:
            rv.bold = True
        set_run_font(rv, font_name, 9.5, "333333", arabic_font=typo.get("arabic_font"), arabic_size_pt=11, lang=lang, is_rtl=rtl)

    # Section 2: Front-matter (lowerRoman)
    fm_sec = doc.add_section(WD_SECTION.NEW_PAGE)
    apply_page_layout_section(fm_sec, paper, margins, gutter_cm=gutter_cm, rtl=rtl)
    configure_section_numbering(fm_sec, preset, role="front_matter", start_page=1)

    toc_style = "TOC Heading" if "TOC Heading" in doc.styles else "Title"
    p_kp = doc.add_paragraph(style=toc_style)
    p_kp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_kp.paragraph_format.first_line_indent = Cm(0)
    p_kp.paragraph_format.space_after = Pt(12)
    if rtl:
        set_paragraph_bidi(p_kp, True)
    r_kp = p_kp.add_run(preface_title)
    r_kp.bold = True
    set_run_font(r_kp, font_name, max(size_pt + 2, 13), color_hex, arabic_font=typo.get("arabic_font"), arabic_size_pt=16, lang=lang, is_rtl=rtl)

    p_kpb = doc.add_paragraph(style="Normal")
    if rtl:
        set_paragraph_bidi(p_kpb, True)
    r_kpb = p_kpb.add_run(preface_body)
    r_kpb.italic = not rtl
    set_run_font(r_kpb, font_name, size_pt, "555555", arabic_font=typo.get("arabic_font"), arabic_size_pt=typo.get("arabic_size_pt", 14), lang=lang, is_rtl=rtl)
    doc.add_page_break()

    include_lot_lof = bool(cap.get("include_lot_lof_in_scaffold", False))
    add_list_field_page(
        doc,
        cap.get("toc_title", "DAFTAR ISI"),
        'TOC \\o "1-3" \\h \\z \\u',
        font_name,
        size_pt,
        color_hex,
        add_trailing_break=include_lot_lof,
    )
    if include_lot_lof:
        t_lbl = cap.get("table_label", "Tabel")
        f_lbl = cap.get("figure_label", "Gambar")
        add_list_field_page(
            doc,
            cap.get("lot_title", "DAFTAR TABEL"),
            f'TOC \\h \\z \\c "{t_lbl}"',
            font_name,
            size_pt,
            color_hex,
            add_trailing_break=True,
        )
        add_list_field_page(
            doc,
            cap.get("lof_title", "DAFTAR GAMBAR"),
            f'TOC \\h \\z \\c "{f_lbl}"',
            font_name,
            size_pt,
            color_hex,
            add_trailing_break=False,
        )


def add_book_back_matter(doc: Document, preset: dict[str, Any], paper: str,
                         margins: dict[str, float], gutter_cm: float,
                         book_title: str, odd_chapter_start: bool,
                         has_bibliography: bool = False) -> None:
    body = preset["body"]
    typo = preset.get("typography", {})
    rtl = bool(typo.get("rtl", False))
    lang = typo.get("lang", "id-ID")
    font_name = body["font_name"]
    size_pt = body["font_size_pt"]
    color_hex = body["color_hex"]
    toc_style = "TOC Heading" if "TOC Heading" in doc.styles else "Title"
    break_type = WD_SECTION.ODD_PAGE if odd_chapter_start else WD_SECTION.NEW_PAGE

    if rtl:
        sections_spec = [
            ("المصادر والمراجع", "[أضف قائمة المصادر والمراجع هنا.]"),
            ("مسرد المصطلحات", "[أضف قائمة المصطلحات وتعريفاتها هنا.]"),
            ("عن المؤلف", "[اكتب نبذة مختصرة عن المؤلف هنا.]"),
        ]
    elif lang.lower().startswith("en"):
        sections_spec = [
            ("REFERENCES", "[Add book references here.]"),
            ("GLOSSARY", "[Add key terms and definitions here.]"),
            ("ABOUT THE AUTHOR", "[Write a short author biography here.]"),
        ]
    else:
        sections_spec = [
            ("DAFTAR PUSTAKA", "[Tambahkan daftar referensi/pustaka buku di sini.]"),
            ("GLOSARIUM", "[Tambahkan daftar istilah penting beserta definisinya di sini.]"),
            ("TENTANG PENULIS", "[Tuliskan biografi singkat penulis di sini.]"),
        ]
    if has_bibliography:
        sections_spec = sections_spec[1:]
    for sec_title, placeholder in sections_spec:
        sec = doc.add_section(break_type)
        apply_page_layout_section(sec, paper, margins, gutter_cm=gutter_cm, rtl=rtl)
        configure_section_numbering(
            sec,
            preset,
            role="chapter",
            start_page=None,
            book_title=book_title,
            chapter_title=sec_title if rtl else sec_title.title(),
        )
        p_t = doc.add_paragraph(style=toc_style)
        p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_t.paragraph_format.first_line_indent = Cm(0)
        p_t.paragraph_format.space_before = Pt(24)
        p_t.paragraph_format.space_after = Pt(12)
        if rtl:
            set_paragraph_bidi(p_t, True)
        r_t = p_t.add_run(sec_title)
        r_t.bold = True
        set_run_font(r_t, font_name, max(size_pt + 2, 13), color_hex, arabic_font=typo.get("arabic_font"), arabic_size_pt=16, lang=lang, is_rtl=rtl)

        p_b = doc.add_paragraph(style="Normal")
        if rtl:
            set_paragraph_bidi(p_b, True)
        r_b = p_b.add_run(placeholder)
        r_b.italic = not rtl
        set_run_font(r_b, font_name, size_pt, "555555", arabic_font=typo.get("arabic_font"), arabic_size_pt=typo.get("arabic_size_pt", 14), lang=lang, is_rtl=rtl)


def parse_md_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip() for cell in s.split("|")]


def is_md_table_separator(line: str) -> bool:
    cells = parse_md_table_row(line)
    return bool(cells) and all(bool(re.match(r"^:?-{2,}:?$", c)) for c in cells)


# ---- Subcommands ----

def cmd_list_presets(_args: argparse.Namespace) -> int:
    presets = load_presets()
    for key, cfg in presets.items():
        m = cfg["margins_cm"]
        pn = cfg.get("page_numbering", {})
        cap = cfg.get("captions", {})
        print(f"- {key}: {cfg['label']}")
        print(
            f"  Paper: {cfg['paper']} | Margins (T,L,B,R): {m['top']},{m['left']},{m['bottom']},{m['right']} cm "
            f"| Numbering: {cfg['numbering_scheme']} | PageNum: {pn.get('mode', 'simple')} | Table: {cfg.get('table_style', 'academic_open')}"
        )
        print(f"  Captions: {cap.get('table_label', 'Tabel')} / {cap.get('figure_label', 'Gambar')} (chapter_prefix={cap.get('include_chapter', False)})")
        print(f"  {cfg['description']}")
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    docx_path = Path(args.file)
    if not docx_path.exists():
        print(f"Error: File not found: {docx_path}", file=sys.stderr)
        return 1

    headings = extract_headings_safe(docx_path)
    if args.format == "json":
        output = json.dumps([asdict(h) for h in headings], indent=2, ensure_ascii=False)
    elif args.format == "tree":
        lines = []
        for h in headings:
            indent = "  " * h.level
            prefix = f"{h.number} " if h.number else ""
            lines.append(f"{indent}- [{h.style}] {prefix}{h.text}")
        output = "\n".join(lines)
    else:
        lines = []
        for h in headings:
            hashes = "#" * (h.level + 1)
            prefix = f"{h.number} " if h.number else ""
            lines.append(f"{hashes} {prefix}{h.text}")
        output = "\n".join(lines)

    if args.output:
        Path(args.output).write_text(output + "\n", encoding="utf-8")
        print(f"Extracted {len(headings)} headings -> {args.output}")
    else:
        print(output)
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    docx_path = Path(args.file)
    if not docx_path.exists():
        print(f"Error: File not found: {docx_path}", file=sys.stderr)
        return 1

    doc = Document(str(docx_path))
    headings = extract_headings_safe(docx_path)

    sections_info = []
    for idx, sec in enumerate(doc.sections, start=1):
        sections_info.append({
            "section": idx,
            "width_cm": round(sec.page_width.cm, 2),
            "height_cm": round(sec.page_height.cm, 2),
            "gutter_cm": round(sec.gutter.cm, 2) if sec.gutter else 0.0,
            "margins_cm": {
                "top": round(sec.top_margin.cm, 2),
                "left": round(sec.left_margin.cm, 2),
                "bottom": round(sec.bottom_margin.cm, 2),
                "right": round(sec.right_margin.cm, 2),
            },
            "page_numbering": get_section_page_num_info(sec),
        })

    level_counts: dict[str, int] = {}
    skipped_levels: list[str] = []
    empty_headings = 0
    prev_level: int | None = None

    for idx, h in enumerate(headings, start=1):
        lvl = h.level + 1
        level_counts[f"H{lvl}"] = level_counts.get(f"H{lvl}", 0) + 1
        if not h.text.strip():
            empty_headings += 1
        if prev_level is not None and lvl > prev_level + 1:
            skipped_levels.append(f"Heading #{idx} '{h.text}' jumps H{prev_level} -> H{lvl}")
        prev_level = lvl

    fake_headings: list[str] = []
    author_line = (doc.core_properties.author or "").strip().lower()
    caption_count = 0
    arabic_paragraphs = 0
    for p in doc.paragraphs:
        sname = p.style.name if p.style else ""
        if sname.lower() == "caption":
            caption_count += 1
        if has_arabic(p.text):
            arabic_paragraphs += 1
        if is_fake_heading(p):
            pt = p.text.strip()
            if author_line and pt.lower() == author_line:
                continue
            if re.match(r"^(Table|Tabel|Figure|Gambar)\s+\d+[\.\:\-–—]", pt, flags=re.IGNORECASE):
                continue
            fake_headings.append(pt)

    rtl_sections = sum(1 for sec in doc.sections if sec._sectPr.find(qn("w:bidi")) is not None)
    normal_st = doc.styles["Normal"] if "Normal" in doc.styles else None
    normal_info = {
        "font": normal_st.font.name if normal_st else None,
        "size_pt": normal_st.font.size.pt if (normal_st and normal_st.font.size) else None,
        "line_spacing": str(normal_st.paragraph_format.line_spacing) if normal_st else None,
    }

    report = {
        "file": str(docx_path),
        "total_paragraphs": len(doc.paragraphs),
        "total_headings": len(headings),
        "total_tables": len(doc.tables),
        "total_captions": caption_count,
        "arabic_paragraphs": arabic_paragraphs,
        "rtl_sections": rtl_sections,
        "normal_style": normal_info,
        "mirror_margins": has_doc_setting(doc, "mirrorMargins"),
        "even_and_odd_headers": has_doc_setting(doc, "evenAndOddHeaders"),
        "heading_counts": level_counts,
        "sections": sections_info,
        "issues": {
            "skipped_levels": skipped_levels,
            "empty_headings": empty_headings,
            "fake_headings_count": len(fake_headings),
            "fake_headings_sample": fake_headings[:10],
        },
        "healthy": (len(skipped_levels) == 0 and empty_headings == 0 and len(fake_headings) == 0),
    }

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Audit Report: {docx_path.name}")
        print(
            f"  Paragraphs: {report['total_paragraphs']} | Headings: {report['total_headings']} ({level_counts}) "
            f"| Tables: {report['total_tables']} | Captions: {report['total_captions']} | Arabic paras: {arabic_paragraphs}"
        )
        print(
            f"  Book/RTL Settings: mirror_margins={report['mirror_margins']} | "
            f"even_and_odd_headers={report['even_and_odd_headers']} | rtl_sections={rtl_sections} | "
            f"Normal={normal_info['font']} {normal_info['size_pt']}pt (ls={normal_info['line_spacing']})"
        )
        for s in sections_info:
            m = s["margins_cm"]
            pn = s["page_numbering"]
            print(
                f"  Section {s['section']}: {s['width_cm']}x{s['height_cm']} cm (gutter={s['gutter_cm']} cm) | "
                f"Margins T={m['top']} L={m['left']} B={m['bottom']} R={m['right']} cm | "
                f"PageNum={pn['format']} (start={pn['start']}, diff_first={pn['different_first_page']})"
            )
        print(f"  Skipped levels: {len(skipped_levels)}")
        for msg in skipped_levels:
            print(f"    - {msg}")
        print(f"  Empty headings: {empty_headings}")
        print(f"  Potential fake headings (manual bold/caps): {len(fake_headings)}")
        for fh in fake_headings[:10]:
            print(f"    - {fh}")
        print(f"  Status: {'HEALTHY' if report['healthy'] else 'NEEDS ATTENTION'}")
    return 0


def cmd_apply_preset(args: argparse.Namespace) -> int:
    presets = load_presets()
    try:
        args.preset = resolve_preset_name(args.preset, presets)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    in_path = Path(args.input)
    out_path = Path(args.output)
    if not in_path.exists():
        print(f"Error: Input file not found: {in_path}", file=sys.stderr)
        return 1

    preset = apply_typography_overrides(presets[args.preset], args)
    typo = preset.get("typography", {})
    rtl = bool(typo.get("rtl", False))
    body = preset["body"]
    margins = parse_margins(args.margins) if args.margins else preset["margins_cm"]
    paper = args.paper if args.paper else preset["paper"]
    gutter_cm = float(preset.get("gutter_cm", 0.0))
    width_cm, _ = PAPER_SIZES_CM[paper.upper()]
    printable_width_cm = width_cm - margins["left"] - margins["right"] - gutter_cm

    doc = Document(str(in_path))
    apply_book_doc_settings(doc, preset)
    apply_page_layout(doc, paper, margins, gutter_cm=gutter_cm, rtl=rtl)
    apply_styles_from_preset(doc, preset, disable_page_break=args.no_page_break)

    if args.page_numbers:
        fm_count = max(0, int(args.front_matter_sections))
        pn_mode = preset.get("page_numbering", {}).get("mode", "simple")
        for idx, sec in enumerate(doc.sections):
            if idx < fm_count:
                configure_section_numbering(
                    sec, preset, role="front_matter", start_page=(1 if idx == 0 else None), header_text=None
                )
            else:
                role = "chapter" if pn_mode in {"skripsi_id", "book_print"} else "main"
                start_pg = 1 if idx == fm_count else None
                configure_section_numbering(
                    sec,
                    preset,
                    role=role,
                    start_page=start_pg,
                    header_text=args.header_text,
                    book_title=args.book_title,
                )

    restyled_tables = 0
    if args.restyle_tables:
        t_style = preset.get("table_style", "academic_open")
        for tbl in doc.tables:
            # Skip 1x1 callout box tables so we never overwrite callout shading/left accent border
            if len(tbl.rows) == 1 and len(tbl.columns) == 1:
                continue
            style_table(tbl, t_style, preset["body"], printable_width_cm)
            restyled_tables += 1

    counter = NumberingCounter(preset["numbering_scheme"])
    promoted = 0
    styled_headings = 0
    first_h1_seen = False

    for p in doc.paragraphs:
        sname = p.style.name if p.style else ""
        lvl = get_heading_level(sname)

        if lvl is None and args.promote_fake_headings and is_fake_heading(p):
            text = p.text.strip()
            lvl = 1 if re.match(r"^BAB\s+", text, re.IGNORECASE) else 2
            p.style = doc.styles[f"Heading {lvl}"]
            promoted += 1

        if lvl is not None and str(lvl) in preset["headings"]:
            cfg = preset["headings"][str(lvl)]
            raw_text = p.text.strip()
            if not raw_text:
                continue
            if args.auto_number:
                clean = strip_heading_prefix(raw_text)
                prefix = counter.next_prefix(lvl)
                final_text = f"{prefix}{clean}"
            else:
                final_text = raw_text
            if cfg.get("uppercase"):
                final_text = final_text.upper()

            p.text = ""
            h_typo = dict(typo)
            h_typo["arabic_size_pt"] = cfg["font_size_pt"] if rtl else cfg["font_size_pt"] + 2
            add_bidi_text_runs(
                p,
                final_text,
                cfg["font_name"],
                cfg["font_size_pt"],
                cfg["color_hex"],
                typo=h_typo,
                bold=cfg["bold"],
                italic=cfg["italic"],
            )
            if rtl or is_predominantly_arabic(final_text):
                set_paragraph_bidi(p, True)

            if lvl == 1 and cfg.get("page_break_before") and not args.no_page_break:
                p.paragraph_format.page_break_before = first_h1_seen
                first_h1_seen = True

            styled_headings += 1
        elif lvl is None and p.text.strip() and (rtl or has_arabic(p.text)):
            # Preserve existing inline run formatting (bold, italic, underline, strike) while splitting BiDi
            orig_runs = [
                (r.text, bool(r.bold), bool(r.italic), bool(r.underline), bool(r.font.strike))
                for r in p.runs
                if r.text
            ]
            raw_p = p.text
            p.text = ""
            if orig_runs:
                for r_text, r_bold, r_italic, r_under, r_strike in orig_runs:
                    before_len = len(p.runs)
                    add_bidi_text_runs(
                        p, r_text, body["font_name"], body["font_size_pt"], body["color_hex"],
                        typo=typo, bold=r_bold, italic=r_italic, strike=r_strike,
                    )
                    if r_under:
                        for nr in p.runs[before_len:]:
                            nr.underline = True
            else:
                add_bidi_text_runs(p, raw_p, body["font_name"], body["font_size_pt"], body["color_hex"], typo=typo)
            apply_paragraph_bidi_if_needed(p, raw_p, typo)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    print(f"Applied preset '{args.preset}' ({paper}, margins {margins['top']}-{margins['left']}-{margins['bottom']}-{margins['right']} cm)")
    print(
        f"  Styled headings: {styled_headings} | Promoted fake headings: {promoted} "
        f"| Restyled tables: {restyled_tables} | Page numbers: {args.page_numbers} -> {out_path}"
    )
    return 0


def cmd_md_to_docx(args: argparse.Namespace) -> int:
    presets = load_presets()
    try:
        args.preset = resolve_preset_name(args.preset, presets)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    in_path = Path(args.input)
    out_path = Path(args.output)
    if not in_path.exists():
        print(f"Error: Markdown file not found: {in_path}", file=sys.stderr)
        return 1

    preset = apply_typography_overrides(presets[args.preset], args)
    typo = preset.get("typography", {})
    rtl = bool(typo.get("rtl", False))
    margins = parse_margins(args.margins) if args.margins else preset["margins_cm"]
    paper = args.paper if args.paper else preset["paper"]
    gutter_cm = float(preset.get("gutter_cm", 0.0))
    width_cm, _ = PAPER_SIZES_CM[paper.upper()]
    printable_width_cm = width_cm - margins["left"] - margins["right"] - gutter_cm
    body = preset["body"]
    cap = preset.get("captions", {})
    pn_mode = preset.get("page_numbering", {}).get("mode", "simple")
    t_style = preset.get("table_style", "academic_open")
    book_title = args.book_title or in_path.stem.replace("_", " ").replace("-", " ").title()
    book_author = args.book_author or ("[اسم المؤلف]" if rtl else "[Nama Penulis]")
    chapter_break = WD_SECTION.ODD_PAGE if args.odd_chapter_start else WD_SECTION.NEW_PAGE

    doc = Document()
    # Author / double-blind metadata
    author_val = "" if getattr(args, "blind", False) else (getattr(args, "author", None) or "").strip()
    doc.core_properties.author = author_val
    apply_book_doc_settings(doc, preset)
    apply_page_layout(doc, paper, margins, gutter_cm=gutter_cm, rtl=rtl)
    apply_styles_from_preset(doc, preset, disable_page_break=args.no_page_break)

    if args.book_scaffold:
        add_book_scaffold(doc, preset, paper, margins, gutter_cm, book_title, book_author)
        main_sec = doc.add_section(chapter_break)
        apply_page_layout_section(main_sec, paper, margins, gutter_cm=gutter_cm, rtl=rtl)
        configure_section_numbering(
            main_sec,
            preset,
            role=("chapter" if pn_mode in {"skripsi_id", "book_print"} else "main"),
            start_page=1,
            header_text=args.header_text,
            book_title=book_title,
        )
    elif args.front_matter or args.toc_placeholder:
        configure_section_numbering(doc.sections[0], preset, role="front_matter", start_page=1)
        add_list_field_page(
            doc,
            cap.get("toc_title", "DAFTAR ISI"),
            'TOC \\o "1-3" \\h \\z \\u',
            body["font_name"],
            body["font_size_pt"],
            body["color_hex"],
            add_trailing_break=bool(args.front_matter),
        )
        if args.front_matter:
            t_lbl = cap.get("table_label", "Tabel")
            f_lbl = cap.get("figure_label", "Gambar")
            add_list_field_page(
                doc,
                cap.get("lot_title", "DAFTAR TABEL"),
                f'TOC \\h \\z \\c "{t_lbl}"',
                body["font_name"],
                body["font_size_pt"],
                body["color_hex"],
                add_trailing_break=True,
            )
            add_list_field_page(
                doc,
                cap.get("lof_title", "DAFTAR GAMBAR"),
                f'TOC \\h \\z \\c "{f_lbl}"',
                body["font_name"],
                body["font_size_pt"],
                body["color_hex"],
                add_trailing_break=False,
            )
        main_sec = doc.add_section(chapter_break)
        apply_page_layout_section(main_sec, paper, margins, gutter_cm=gutter_cm)
        configure_section_numbering(
            main_sec,
            preset,
            role=("chapter" if pn_mode in {"skripsi_id", "book_print"} else "main"),
            start_page=1,
            header_text=args.header_text,
            book_title=book_title,
        )
    else:
        configure_section_numbering(
            doc.sections[0],
            preset,
            role=("chapter" if pn_mode in {"skripsi_id", "book_print"} else "main"),
            start_page=1,
            header_text=args.header_text,
            book_title=book_title,
        )

    body_start = len(doc.paragraphs)
    global _ACTIVE_FN_CTX
    raw_lines = in_path.read_text(encoding="utf-8").splitlines()
    lines, fn_defs = extract_markdown_footnotes(raw_lines)
    _ACTIVE_FN_CTX = {"defs": fn_defs, "id_map": {}, "ordered": [], "next_id": 1}
    counter = NumberingCounter(preset["numbering_scheme"])
    in_code_block = False
    in_bibliography = False
    has_bibliography = False
    first_h1_seen = False
    heading_count = 0
    table_count = 0
    figure_count = 0
    chapter_num = 0
    injected_words = 0
    author_block_done = False
    pending_table_caption: str | None = None

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            in_code_block = not in_code_block
            i += 1
            continue

        if not in_code_block and stripped == "---":
            i += 1
            continue

        if in_code_block:
            p = doc.add_paragraph()
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.left_indent = Cm(0.75)
            p.paragraph_format.line_spacing = 1.0
            r = p.add_run(line)
            set_run_font(r, "Consolas", 9.5, body["color_hex"])
            i += 1
            continue

        if stripped.lower() == "<!-- mainmatter -->":
            sec = doc.add_section(chapter_break)
            apply_page_layout_section(sec, paper, margins, gutter_cm=gutter_cm)
            configure_section_numbering(
                sec,
                preset,
                role=("chapter" if pn_mode in {"skripsi_id", "book_print"} else "main"),
                start_page=1,
                header_text=args.header_text,
                book_title=book_title,
            )
            first_h1_seen = False
            i += 1
            continue

        # Novel / Book Scene Break: ***
        if stripped == "***" or stripped == "* * *":
            add_scene_break(doc, body)
            injected_words += count_words(doc.paragraphs[-1].text)
            i += 1
            continue

        if not stripped or stripped == "---" or stripped.startswith("<!--"):
            i += 1
            continue

        # Table caption directive: "Tabel: Judul" or "Table: Title"
        m_tcap = re.match(r"^(?:Tabel|Table)\s*:\s*(.+)$", stripped, re.IGNORECASE)
        if m_tcap:
            pending_table_caption = m_tcap.group(1).strip()
            i += 1
            continue

        # Markdown pipe table
        if "|" in stripped and i + 1 < len(lines) and is_md_table_separator(lines[i + 1]):
            header_cells = parse_md_table_row(lines[i])
            i += 2
            data_rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i].strip() and lines[i].strip():
                data_rows.append(parse_md_table_row(lines[i]))
                i += 1

            table_count += 1
            if pending_table_caption:
                p_cap = add_caption_paragraph(
                    doc,
                    cap.get("table_label", "Tabel"),
                    pending_table_caption,
                    chapter_num=chapter_num,
                    seq_num=table_count,
                    preset=preset,
                    keep_with_next=True,
                )
                # The Markdown directive already counts its own "Tabel:" label as one word.
                injected_words += count_words(p_cap.text) - count_words(pending_table_caption) - 1
                pending_table_caption = None

            num_cols = max(len(header_cells), max((len(r) for r in data_rows), default=0))
            tbl = doc.add_table(rows=1 + len(data_rows), cols=num_cols)
            for c_idx, val in enumerate(header_cells):
                p_cell = tbl.rows[0].cells[c_idx].paragraphs[0]
                p_cell.text = ""
                add_inline_markdown_runs(p_cell, val, body["font_name"], max(body["font_size_pt"] - 1, 9.5), body["color_hex"], typo=typo)
            for r_idx, row_vals in enumerate(data_rows, start=1):
                for c_idx in range(num_cols):
                    val = row_vals[c_idx] if c_idx < len(row_vals) else ""
                    p_cell = tbl.rows[r_idx].cells[c_idx].paragraphs[0]
                    p_cell.text = ""
                    add_inline_markdown_runs(p_cell, val, body["font_name"], max(body["font_size_pt"] - 1, 9.5), body["color_hex"], typo=typo)
            style_table(tbl, t_style, body, printable_width_cm)
            continue

        # Image: ![Caption](path)
        m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if m_img:
            alt_text = m_img.group(1).strip()
            img_ref = m_img.group(2).strip()
            img_path = Path(img_ref)
            if not img_path.is_absolute():
                img_path = (in_path.parent / img_path).resolve()
            figure_count += 1
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.first_line_indent = Cm(0)
            p_img.paragraph_format.keep_with_next = True
            if img_path.exists():
                run_img = p_img.add_run()
                run_img.add_picture(str(img_path), width=Cm(min(printable_width_cm * 0.85, 13.0)))
            else:
                r_miss = p_img.add_run(f"[Gambar tidak ditemukan: {img_ref}]")
                r_miss.italic = True
                set_run_font(r_miss, body["font_name"], body["font_size_pt"], "AA0000")
            injected_words -= count_words(_strip_md_for_wordcount(stripped))
            if alt_text:
                p_cap = add_caption_paragraph(
                    doc,
                    cap.get("figure_label", "Gambar"),
                    alt_text,
                    chapter_num=chapter_num,
                    seq_num=figure_count,
                    preset=preset,
                    keep_with_next=False,
                )
                injected_words += count_words(p_cap.text)
            i += 1
            continue

        # Heading
        m_heading = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", stripped)
        if m_heading:
            lvl = len(m_heading.group(1))
            text = m_heading.group(2).strip()
            cfg = preset["headings"].get(str(min(lvl, 4)), preset["headings"]["4"])

            if args.auto_number and lvl <= 4:
                numbered = f"{counter.next_prefix(lvl)}{strip_heading_prefix(text)}"
                injected_words += count_words(numbered) - count_words(text)
                text = numbered
            if cfg.get("uppercase"):
                text = text.upper()

            if lvl == 1:
                chapter_num += 1
                if pn_mode in {"skripsi_id", "book_print"} and not args.no_page_break:
                    if first_h1_seen:
                        sec = doc.add_section(chapter_break)
                        apply_page_layout_section(sec, paper, margins, gutter_cm=gutter_cm, rtl=rtl)
                        configure_section_numbering(
                            sec,
                            preset,
                            role="chapter",
                            start_page=None,
                            header_text=args.header_text,
                            book_title=book_title,
                            chapter_title=text,
                        )
                    elif pn_mode == "book_print":
                        configure_section_numbering(
                            doc.sections[-1],
                            preset,
                            role="chapter",
                            start_page=1,
                            header_text=args.header_text,
                            book_title=book_title,
                            chapter_title=text,
                        )
                first_h1_seen = True

            p = doc.add_paragraph(style=f"Heading {lvl}")
            h_typo = dict(typo)
            h_typo["arabic_size_pt"] = cfg["font_size_pt"] if rtl else cfg["font_size_pt"] + 2
            add_bidi_text_runs(
                p,
                text,
                cfg["font_name"],
                cfg["font_size_pt"],
                cfg["color_hex"],
                typo=h_typo,
                bold=cfg["bold"],
                italic=cfg["italic"],
            )
            if rtl or is_predominantly_arabic(text):
                set_paragraph_bidi(p, True)
            has_bibliography = has_bibliography or is_bib_heading(text)
            if lvl <= 2:
                if is_bib_heading(text):
                    in_bibliography = True
                    if not args.no_page_break and heading_count > 0:
                        p.paragraph_format.page_break_before = True
                else:
                    in_bibliography = False
            if lvl == 1:
                if pn_mode in {"skripsi_id", "book_print"}:
                    p.paragraph_format.page_break_before = False
                elif cfg.get("page_break_before") and not args.no_page_break:
                    p.paragraph_format.page_break_before = heading_count > 0
                if not author_block_done and not getattr(args, "blind", False) and not args.book_scaffold:
                    a_name = (getattr(args, "author", None) or "").strip()
                    a_aff = (getattr(args, "affiliation", None) or "").strip()
                    a_email = (getattr(args, "email", None) or "").strip()
                    for a_val, a_sz, a_b, a_it, a_after in (
                        (a_name, 11.0, True, False, 2 if (a_aff or a_email) else 10),
                        (a_aff, 10.0, False, False, 2 if a_email else 10),
                        (a_email, 10.0, False, True, 10),
                    ):
                        if a_val:
                            ap = doc.add_paragraph(style="Normal")
                            ap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            ap.paragraph_format.first_line_indent = Cm(0)
                            ap.paragraph_format.space_before = Pt(0)
                            ap.paragraph_format.space_after = Pt(a_after)
                            ar = ap.add_run(a_val)
                            ar.bold = a_b
                            ar.italic = a_it
                            set_run_font(ar, body["font_name"], a_sz, body["color_hex"])
                            injected_words += count_words(a_val)
                    author_block_done = True
            heading_count += 1
            i += 1
            continue

        m_bullet = re.match(r"^[-*+]\s+(.+)$", stripped)
        if m_bullet:
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.first_line_indent = Cm(0)
            add_inline_markdown_runs(p, m_bullet.group(1), body["font_name"], body["font_size_pt"], body["color_hex"], typo=typo)
            i += 1
            continue

        m_num = re.match(r"^\d+\.\s+(.+)$", stripped)
        if m_num:
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.first_line_indent = Cm(0)
            add_inline_markdown_runs(p, m_num.group(1), body["font_name"], body["font_size_pt"], body["color_hex"], typo=typo)
            i += 1
            continue

        # Callout Box: > [!NOTE] / > [!TIP] / > [!IMPORTANT] / > [!WARNING]
        m_alert = CALLOUT_RE.match(stripped)
        if m_alert:
            alert_type = m_alert.group(1).upper()
            callout_lines: list[str] = []
            if m_alert.group(2).strip():
                callout_lines.append(m_alert.group(2).strip())
            i += 1
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_body = re.sub(r"^>\s*", "", lines[i].strip())
                if q_body:
                    callout_lines.append(q_body)
                i += 1
            add_callout_box(doc, alert_type, callout_lines or [""], body, printable_width_cm, typo=typo)
            # The Markdown "[!TYPE]" marker counts as one word; the box shows a label instead.
            injected_words += count_words(CALLOUT_STYLES[alert_type][0]) - 1
            continue

        m_quote = re.match(r"^>\s*(.+)$", stripped)
        if m_quote:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(1.25)
            p.paragraph_format.first_line_indent = Cm(0)
            add_inline_markdown_runs(p, m_quote.group(1), body["font_name"], body["font_size_pt"], "444444", typo=typo)
            i += 1
            continue

        p = doc.add_paragraph(style="Normal")
        if in_bibliography:
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.first_line_indent = Cm(-1.0)
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(4)
            add_inline_markdown_runs(p, stripped, body["font_name"], max(body["font_size_pt"] - 1.0, 9.5), body["color_hex"], typo=typo)
        else:
            add_inline_markdown_runs(p, stripped, body["font_name"], body["font_size_pt"], body["color_hex"], typo=typo)
        i += 1

    ordered_notes = list(_ACTIVE_FN_CTX["ordered"]) if _ACTIVE_FN_CTX else []
    _ACTIVE_FN_CTX = None
    if ordered_notes:
        fn_xml = build_footnotes_xml(ordered_notes, body["font_name"], size_pt=max(body["font_size_pt"] - 2.0, 8.5), typo=typo)
        attach_footnotes_part(doc, fn_xml)

    body_end = len(doc.paragraphs)
    if args.back_matter:
        add_book_back_matter(doc, preset, paper, margins, gutter_cm, book_title, bool(args.odd_chapter_start), has_bibliography)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path))
    print(
        f"Converted Markdown -> {out_path} (preset='{args.preset}', paper='{paper}', sections={len(doc.sections)}, "
        f"headings={heading_count}, footnotes={len(ordered_notes)}, tables={table_count}, figures={figure_count}, "
        f"margins={margins['top']}-{margins['left']}-{margins['bottom']}-{margins['right']} cm, gutter={gutter_cm} cm)"
    )
    if not getattr(args, "no_verify", False):
        report = verify_sitaka_word(
            in_path, out_path, injected_words=injected_words, strict=True, body_range=(body_start, body_end)
        )
        return 0 if report["passed"] else 1
    return 0



def cmd_compile(args: argparse.Namespace) -> int:
    """Compile multiple Markdown chapters into one unified .md with deduplicated A-Z bibliography and zero-orphan check."""
    inputs = [Path(p) for p in args.inputs]
    for p in inputs:
        if not p.is_file():
            print(f"Error: File not found: {p}", file=sys.stderr)
            return 1

    body_parts: list[str] = []
    all_fn_defs: dict[str, str] = {}
    all_bib_entries: list[str] = []

    for p in inputs:
        raw = p.read_text(encoding="utf-8")
        # Split bibliography section if present
        bib_m = re.search(r"^##\s+(Daftar Pustaka|References|Bibliography).*$", raw, flags=re.M | re.I)
        if bib_m:
            pre_bib = raw[:bib_m.start()]
            bib_raw = raw[bib_m.end():].strip()
            for line in bib_raw.splitlines():
                ls = line.strip()
                if ls:
                    all_bib_entries.append(ls)
        else:
            pre_bib = raw

        clean_lines, fn_defs = extract_markdown_footnotes(pre_bib.splitlines())
        all_fn_defs.update(fn_defs)
        body_parts.append("\n".join(clean_lines).strip())

    merged_body = "\n\n---\n\n".join(bp for bp in body_parts if bp)

    # Deduplicate & sort bibliography A-Z
    seen: set[str] = set()
    dedup_bib: list[str] = []
    for entry in all_bib_entries:
        key = re.sub(r"\s+", " ", entry).lower()
        if key not in seen:
            seen.add(key)
            dedup_bib.append(entry)
    dedup_bib.sort(key=lambda e: re.sub(r"[^a-z0-9 ]", "", e.lower()))

    # Zero-orphan check on footnotes
    inline_refs = set(FN_REF_RE.findall(merged_body))
    def_keys = set(all_fn_defs.keys())
    missing_defs = sorted(inline_refs - def_keys)
    orphan_defs = sorted(def_keys - inline_refs)

    out_parts = [merged_body]
    if all_fn_defs:
        def sort_key(k: str):
            return (0, int(k)) if k.isdigit() else (1, k)
        notes_block = "\n".join(f"[^{k}]: {all_fn_defs[k]}" for k in sorted(all_fn_defs.keys(), key=sort_key))
        out_parts.append(f"## Catatan Kaki (Notes)\n\n{notes_block}")
    if dedup_bib:
        bib_title = args.bib_title or "Daftar Pustaka"
        out_parts.append(f"## {bib_title}\n\n" + "\n\n".join(dedup_bib))

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n\n---\n\n".join(out_parts) + "\n", encoding="utf-8")

    print(f"Compiled {len(inputs)} file(s) -> {out_path}")
    print(f"Footnotes: {len(inline_refs)} inline / {len(def_keys)} defs | missing={missing_defs} | orphan={orphan_defs}")
    print(f"Bibliography: {len(all_bib_entries)} raw -> {len(dedup_bib)} deduplicated A-Z")
    if missing_defs or orphan_defs:
        return 1
    return 0


def cmd_quick(args: argparse.Namespace) -> int:
    """One-command smart runner: auto-detects .md vs .docx, applies best preset bundle, and audits output."""
    presets = load_presets()
    try:
        resolved_preset = resolve_preset_name(args.preset, presets)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"Error: File not found: {in_path}", file=sys.stderr)
        return 1

    ext = in_path.suffix.lower()
    if ext not in {".md", ".markdown", ".docx"}:
        print(f"Error: Unsupported file extension '{ext}'. Use a .md or .docx file.", file=sys.stderr)
        return 1

    short_tag = args.preset.strip().lower()
    out_path = Path(args.output) if args.output else in_path.with_name(f"{in_path.stem}_{short_tag}.docx")
    is_book = resolved_preset in BOOK_PRESETS
    is_fm = resolved_preset in FRONT_MATTER_PRESETS

    ns = argparse.Namespace(**vars(args))
    ns.preset = resolved_preset
    ns.output = str(out_path)
    ns.auto_number = not getattr(args, "no_auto_number", False)
    if ext in {".md", ".markdown"} and resolved_preset == "journal-intl" and ns.auto_number:
        sample = in_path.read_text(encoding="utf-8")
        if re.search(r"^#{1,3}\s+(?:[IVX]+\.|BAB\s+|\d+\.)\s+", sample, flags=re.M):
            ns.auto_number = False
    ns.no_page_break = getattr(args, "no_page_break", False)

    if ext in {".md", ".markdown"}:
        ns.toc_placeholder = False
        ns.front_matter = is_fm and (not getattr(args, "no_scaffold", False))
        ns.book_scaffold = is_book and (not getattr(args, "no_scaffold", False))
        ns.back_matter = is_book and (not getattr(args, "no_scaffold", False))
        rc = cmd_md_to_docx(ns)
    else:
        ns.promote_fake_headings = True
        ns.page_numbers = True
        ns.front_matter_sections = getattr(args, "front_matter_sections", 0)
        ns.restyle_tables = True
        rc = cmd_apply_preset(ns)

    if rc != 0:
        return rc

    if not getattr(args, "no_audit", False):
        print("")
        cmd_audit(argparse.Namespace(file=str(out_path), json=False))
    return 0


def add_typography_args(sp: argparse.ArgumentParser) -> None:
    sp.add_argument("--font", help="Override Latin/main font family (e.g. 'Times New Roman', 'Georgia', 'Cambria')")
    sp.add_argument("--font-size", type=float, help="Override body font size in pt")
    sp.add_argument("--arabic-font", help="Override Complex Script/Arabic font (e.g. 'Amiri', 'Traditional Arabic', 'Sakkal Majalla')")
    sp.add_argument("--arabic-size", type=float, help="Override Arabic font size (w:szCs) in pt")
    sp.add_argument("--line-spacing", help="Override line spacing: multiple (1.0, 1.15, 1.5, 2.0) or pt ('18pt', 'exact:18pt', 'atleast:18pt')")
    sp.add_argument("--space-before", type=float, help="Override body paragraph space before in pt")
    sp.add_argument("--space-after", type=float, help="Override body paragraph space after in pt")
    sp.add_argument("--first-line-indent", type=float, help="Override body first-line indent in cm")
    sp.add_argument("--hanging-indent", type=float, help="Apply hanging indent in cm (e.g. 1.25 for APA references)")
    sp.add_argument("--align", choices=["left", "right", "center", "justify"], help="Override body paragraph alignment")
    sp.add_argument("--lang", help="Override proofing language tag (e.g. 'id-ID', 'en-US', 'ar-SA')")
    sp.add_argument("--rtl", action="store_true", help="Force full Right-to-Left (RTL) document direction")


def build_parser() -> argparse.ArgumentParser:
    paper_choices = ["A4", "Letter", "F4", "UNESCO", "B5", "A5", "14X20", "13X19"]
    p = argparse.ArgumentParser(prog="sitaka_word", description="MS Word Heading, Margin, Page Numbering, Book & Multilingual Typography Manager")
    sub = p.add_subparsers(dest="command", required=True)

    sp_list = sub.add_parser("list-presets", help="List available heading & layout presets")
    sp_list.set_defaults(func=cmd_list_presets)

    sp_quick = sub.add_parser("quick", help="One-command smart mode: auto-detect .md/.docx, apply best preset bundle, and audit")
    sp_quick.add_argument("input", help="Input .md or .docx file")
    sp_quick.add_argument("preset", nargs="?", default="journal-intl", help="Preset ID or short alias (default: journal-intl)")
    sp_quick.add_argument("--author", help="Optional author name below H1 & in DOCX metadata")
    sp_quick.add_argument("--affiliation", help="Optional affiliation line below author")
    sp_quick.add_argument("--email", help="Optional email/ORCID line below affiliation")
    sp_quick.add_argument("--blind", action="store_true", help="Double-blind mode: omit author block and scrub DOCX author metadata")
    sp_quick.add_argument("--no-verify", action="store_true", help="Skip strict post-export verification gate")
    sp_quick.add_argument("--output", "-o", help="Optional output .docx path (default: <input>_<preset>.docx)")
    sp_quick.add_argument("--margins", help="Override margins in cm as TOP,LEFT,BOTTOM,RIGHT")
    sp_quick.add_argument("--paper", choices=paper_choices, help="Override paper size")
    sp_quick.add_argument("--book-title", help="Book title for cover & even-page running header")
    sp_quick.add_argument("--book-author", help="Book author for cover & copyright page")
    sp_quick.add_argument("--odd-chapter-start", action="store_true", help="Force chapters to start on odd (right-hand) pages")
    sp_quick.add_argument("--header-text", help="Optional running header text")
    sp_quick.add_argument("--front-matter-sections", type=int, default=0, help="Leading sections treated as lowerRoman when input is .docx")
    sp_quick.add_argument("--no-auto-number", action="store_true", help="Keep existing heading text without auto-numbering")
    sp_quick.add_argument("--no-scaffold", action="store_true", help="Skip automatic front-matter / book scaffold pages")
    sp_quick.add_argument("--no-page-break", action="store_true", help="Disable automatic page/section break before Heading 1")
    sp_quick.add_argument("--no-audit", action="store_true", help="Skip automatic post-run audit")
    add_typography_args(sp_quick)
    sp_quick.set_defaults(func=cmd_quick)

    sp_cmp = sub.add_parser("compile", help="Compile multi-chapter Markdown into one unified .md with deduplicated A-Z bibliography & zero-orphan check")
    sp_cmp.add_argument("inputs", nargs="+", help="Ordered list of input .md files")
    sp_cmp.add_argument("--output", "-o", required=True, help="Output unified .md path")
    sp_cmp.add_argument("--bib-title", default="Daftar Pustaka", help="Bibliography heading title (default: Daftar Pustaka)")
    sp_cmp.set_defaults(func=cmd_compile)

    sp_ext = sub.add_parser("extract", help="Extract headings & numbering from a .docx file")
    sp_ext.add_argument("file", help="Path to .docx file")
    sp_ext.add_argument("--format", choices=["md", "json", "tree"], default="md")
    sp_ext.add_argument("--output", "-o", help="Optional output file path")
    sp_ext.set_defaults(func=cmd_extract)

    sp_aud = sub.add_parser("audit", help="Audit heading hierarchy, fake headings, tables, captions, Arabic/RTL, margins & page numbering")
    sp_aud.add_argument("file", help="Path to .docx file")
    sp_aud.add_argument("--json", action="store_true", help="Output JSON report")
    sp_aud.set_defaults(func=cmd_audit)

    sp_app = sub.add_parser("apply-preset", help="Apply heading styles, numbering, margin, page numbers, typography & table layout preset to .docx")
    sp_app.add_argument("input", help="Input .docx path")
    sp_app.add_argument("output", help="Output .docx path")
    sp_app.add_argument("--preset", default="thesis-id", help="Preset name or alias (see list-presets)")
    sp_app.add_argument("--margins", help="Override margins in cm as TOP,LEFT,BOTTOM,RIGHT (e.g. 4,4,3,3)")
    sp_app.add_argument("--paper", choices=paper_choices, help="Override paper size")
    sp_app.add_argument("--auto-number", action="store_true", help="Apply preset numbering prefixes to headings")
    sp_app.add_argument("--promote-fake-headings", action="store_true", help="Promote manual bold/BAB Normal paragraphs to Heading styles")
    sp_app.add_argument("--page-numbers", action="store_true", help="Configure preset Roman/Arabic section page numbers & headers/footers")
    sp_app.add_argument("--front-matter-sections", type=int, default=0, help="Number of leading sections treated as lowerRoman front-matter (with --page-numbers)")
    sp_app.add_argument("--header-text", help="Optional running header text for body pages")
    sp_app.add_argument("--book-title", help="Book title for even-page running headers in book presets")
    sp_app.add_argument("--restyle-tables", action="store_true", help="Restyle existing tables according to preset (academic_open or grid_modern)")
    sp_app.add_argument("--no-page-break", action="store_true", help="Disable automatic page break before Heading 1")
    add_typography_args(sp_app)
    sp_app.set_defaults(func=cmd_apply_preset)

    sp_md = sub.add_parser("md-to-docx", help="Convert Markdown (ID/EN/AR, headings, tables, images, callouts, captions) to formatted .docx")
    sp_md.add_argument("input", help="Input .md path")
    sp_md.add_argument("output", help="Output .docx path")
    sp_md.add_argument("--preset", default="journal-intl", help="Preset name or alias (default: journal-intl)")
    sp_md.add_argument("--author", help="Optional author name below H1 & in DOCX metadata")
    sp_md.add_argument("--affiliation", help="Optional affiliation line below author")
    sp_md.add_argument("--email", help="Optional email/ORCID line below affiliation")
    sp_md.add_argument("--blind", action="store_true", help="Double-blind mode: omit author block and scrub DOCX author metadata")
    sp_md.add_argument("--no-verify", action="store_true", help="Skip strict post-export verification gate")
    sp_md.add_argument("--margins", help="Override margins in cm as TOP,LEFT,BOTTOM,RIGHT")
    sp_md.add_argument("--paper", choices=paper_choices, help="Override paper size")
    sp_md.add_argument("--auto-number", action="store_true", help="Auto-number headings according to preset scheme")
    sp_md.add_argument("--toc-placeholder", action="store_true", help="Insert native Word TOC field in front-matter section")
    sp_md.add_argument("--front-matter", action="store_true", help="Insert lowerRoman front-matter with Daftar Isi, Daftar Tabel & Daftar Gambar before Arabic main matter")
    sp_md.add_argument("--book-scaffold", action="store_true", help="Generate full book front-matter (Cover, Copyright/ISBN-KDT, Kata Pengantar, Daftar Isi/Tabel/Gambar)")
    sp_md.add_argument("--back-matter", action="store_true", help="Append book back-matter sections (Daftar Pustaka, Glosarium, Tentang Penulis)")
    sp_md.add_argument("--book-title", help="Book title for cover & even-page running header")
    sp_md.add_argument("--book-author", help="Book author for cover & copyright page")
    sp_md.add_argument("--odd-chapter-start", action="store_true", help="Force every chapter to start on an odd (right-hand) page for print publishing")
    sp_md.add_argument("--header-text", help="Optional running header text for body pages")
    sp_md.add_argument("--no-page-break", action="store_true", help="Disable automatic section/page break before Heading 1")
    add_typography_args(sp_md)
    sp_md.set_defaults(func=cmd_md_to_docx)

    return p


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
