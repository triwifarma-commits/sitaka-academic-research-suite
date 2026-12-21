# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx", "lxml", "bibtexparser", "citeproc-py"]
# ///
"""CSL citation & footnote engine for /sitaka-mendeley (adapted from mendeley-cite-skill, MIT).

Resolves [@key] markers from BibTeX, RIS, or CSL-JSON with any CSL 1.0 style.
Modes:
  hybrid (default)  .md -> resolved .md + .docx
  md-only           .md -> resolved .md ([^N] notes for note styles, plus bibliography)
  docx-only         .docx with [@key] -> new *_cited.docx (never edits the input)
--word-field csl writes Mendeley Desktop (Cite-O-Matic) fields instead of plain text.
Exit codes: 0 ok, 1 bad input, 2 DOCX integrity failure, 3 --strict gate failure.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
import uuid
import zipfile
from pathlib import Path
from typing import Any

from citeproc import (
    Citation,
    CitationItem,
    CitationStylesBibliography,
    CitationStylesStyle,
    formatter,
)
from citeproc.source import Locator
from citeproc.source.json import CiteProcJSON
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
FOOTNOTE_REL_TYPE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"
)
FOOTNOTE_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"
)
DEFAULT_STYLE = (
    Path(__file__).resolve().parent.parent / "resources" / "csl" / "chicago-note-id.csl"
)

CITE_GROUP_RE = re.compile(r"\[((?:@[\w:\-\.]+[^;\]]*)(?:;\s*@[\w:\-\.]+[^;\]]*)*)\]")
CITE_ITEM_RE = re.compile(
    r"@([\w:\-\.]+)(?:,\s*(?:p\.|pp\.|hlm\.|h\.|vol\.|bab|ch\.)?\s*([^;\]]+?))?$"
)
CITE = r"\[@[\w:\-\.]+[^;\]]*(?:;\s*@[\w:\-\.]+[^;\]]*)*\]"
CLOSING_QUOTES = "[”\"’'»]"
UNPARSED_RE = re.compile(r"\[[^\[\]\n]*(?<![\w.])@\w[^\[\]\n]*\]")
CODE_RE = re.compile(r"^[ \t]*(?P<f>`{3,}|~{3,})[^\n]*\n.*?^[ \t]*(?P=f)[ \t]*$|(?<!`)(?P<i>`+)(?!`)[^\n]+?(?<!`)(?P=i)(?!`)", re.M | re.S)
CODE_TOKEN_RE = re.compile("\ue000(\\d+)\ue001")
MENDELEY_PROFILE = Path.home() / ".config" / "sitaka-research" / "mendeley_profile.json"


def mask_code(text: str) -> tuple[str, list[str]]:
    """Swap fenced blocks and inline code for placeholders so markers inside code stay literal."""
    code: list[str] = []

    def hide(m: re.Match[str]) -> str:
        code.append(m.group(0))
        return f"\ue000{len(code) - 1}\ue001"

    return CODE_RE.sub(hide, text), code


def restore_code(text: str, code: list[str]) -> str:
    return CODE_TOKEN_RE.sub(lambda m: code[int(m.group(1))], text)


# ---------------------------------------------------------------------------
# Reference Parsing (.bib, .ris, CSL-JSON)
# ---------------------------------------------------------------------------


LATEX_ACCENTS = dict(zip("`'^\"~=.uvHcdkr", "\u0300\u0301\u0302\u0308\u0303\u0304\u0307\u0306\u030c\u030b\u0327\u0323\u0328\u030a"))
LATEX_ACCENT_RE = re.compile(r"\\(?:(?P<s>[`'^\"~=.])\s*|(?P<c>[uvHcdkr])(?:\s+|(?=\{)))\{?\\?(?P<l>[A-Za-z])\}?")
LATEX_LETTERS = dict(zip("ss ae AE oe OE aa AA o O l L i".split(), "ß æ Æ œ Œ å Å ø Ø ł Ł i".split()))


def _split_bibtex_authors(raw: str) -> list[dict[str, str]]:
    authors: list[dict[str, str]] = []
    for part in re.split(r"\s+and\s+", raw.strip(), flags=re.IGNORECASE):
        part = part.strip()
        if part.startswith("{") and part.endswith("}"):
            authors.append({"family": _clean_tex(part)})  # braced = corporate author, never split
            continue
        part = _clean_tex(part)
        if not part:
            continue
        if "," in part:
            family, given = [s.strip() for s in part.split(",", 1)]
            authors.append({"family": family, "given": given})
        else:
            tokens = part.split()
            if len(tokens) == 1:
                authors.append({"family": tokens[0]})
            else:
                authors.append({"family": tokens[-1], "given": " ".join(tokens[:-1])})
    return authors


def _bibtex_type_to_csl(entry_type: str) -> str:
    mapping = {
        "article": "article-journal",
        "book": "book",
        "incollection": "chapter",
        "inbook": "chapter",
        "inproceedings": "paper-conference",
        "conference": "paper-conference",
        "phdthesis": "thesis",
        "mastersthesis": "thesis",
        "techreport": "report",
        "misc": "webpage",
        "online": "webpage",
    }
    return mapping.get(entry_type.lower(), "article-journal")


def _clean_tex(value: str) -> str:
    value = value.strip()
    if value.startswith("{") and value.endswith("}"):
        value = value[1:-1]
    value = LATEX_ACCENT_RE.sub(lambda m: m.group("l") + LATEX_ACCENTS[m.group("s") or m.group("c")], value)
    value = re.sub(r"\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i)(?![A-Za-z])\s*", lambda m: LATEX_LETTERS[m.group(1)], value)
    value = unicodedata.normalize("NFC", value)
    value = re.sub(r"\\([&%$#_])", r"\1", value)
    value = value.replace("{", "").replace("}", "")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _parse_bib_entries(text: str) -> list[dict[str, Any]]:
    raw_entries: list[tuple[str, str, dict[str, str]]] = []
    try:
        import bibtexparser  # type: ignore

        if hasattr(bibtexparser, "parse_string"):
            lib = bibtexparser.parse_string(text)
            for e in lib.entries:
                fields = {k.lower(): str(v.value) for k, v in e.fields_dict.items()}
                raw_entries.append((e.key, e.entry_type, fields))
        else:
            db = bibtexparser.loads(text)
            for e in db.entries:
                fields = {k.lower(): str(v) for k, v in e.items() if k not in ("ID", "ENTRYTYPE")}
                raw_entries.append((e["ID"], e["ENTRYTYPE"], fields))
    except Exception:
        # Lightweight fallback parser for simple BibTeX entries
        for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,([\s\S]*?)\n\s*\}", text):
            etype, key, body = m.group(1), m.group(2), m.group(3)
            fields: dict[str, str] = {}
            for fm in re.finditer(r"(\w+)\s*=\s*(?:\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}|\"([^\"]*)\"|([^,\n]+))", body):
                val = fm.group(2) if fm.group(2) is not None else (fm.group(3) if fm.group(3) is not None else fm.group(4))
                fields[fm.group(1).lower()] = val.strip()
            raw_entries.append((key, etype, fields))

    csl_items: list[dict[str, Any]] = []
    for key, etype, f in raw_entries:
        item: dict[str, Any] = {
            "id": key,
            "type": _bibtex_type_to_csl(etype),
        }
        if "title" in f:
            item["title"] = _clean_tex(f["title"])
        if "author" in f:
            item["author"] = _split_bibtex_authors(f["author"])
        if "editor" in f:
            item["editor"] = _split_bibtex_authors(f["editor"])
        if "journal" in f:
            item["container-title"] = _clean_tex(f["journal"])
        elif "booktitle" in f:
            item["container-title"] = _clean_tex(f["booktitle"])
        if "year" in f:
            ym = re.search(r"(\d{4})", f["year"])
            if ym:
                item["issued"] = {"date-parts": [[int(ym.group(1))]]}
        for src, dst in [
            ("volume", "volume"),
            ("number", "issue"),
            ("pages", "page"),
            ("publisher", "publisher"),
            ("address", "publisher-place"),
            ("doi", "DOI"),
            ("url", "URL"),
            ("mendeley_id", "mendeley_id"),
            ("mendeley-id", "mendeley_id"),
        ]:
            if src in f and f[src].strip():
                val = _clean_tex(f[src])
                if dst == "page":
                    val = val.replace("--", "-")
                item[dst] = val
        csl_items.append(item)
    return csl_items


def _parse_ris_entries(text: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    authors: list[dict[str, str]] = []
    counter = 1

    def flush() -> None:
        nonlocal current, authors, counter
        if not current:
            return
        if authors:
            current["author"] = authors
        if "id" not in current:
            base = authors[0]["family"].lower() if authors else "ref"
            yr = ""
            if "issued" in current:
                yr = str(current["issued"]["date-parts"][0][0])
            stem = re.sub(r"[^a-z0-9]+", "", f"{base}{yr}") or "ref"
            taken = {it["id"] for it in items}
            current["id"] = stem
            while current["id"] in taken:
                counter += 1
                current["id"] = f"{stem}-{counter}"
        items.append(current)
        current = {}
        authors = []

    type_map = {
        "JOUR": "article-journal",
        "BOOK": "book",
        "CHAP": "chapter",
        "CONF": "paper-conference",
        "CPAPER": "paper-conference",
        "DATA": "dataset",
        "GEN": "article",
        "THES": "thesis",
        "RPRT": "report",
        "ELEC": "webpage",
    }

    for line in text.splitlines():
        m = re.match(r"^([A-Z0-9]{2})\s{2}-\s?(.*)$", line)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "TY":
            current = {"type": type_map.get(val, "article-journal")}
            authors = []
        elif tag == "ER":
            flush()
        elif tag in ("AU", "A1"):
            family, _, given = val.partition(",")
            authors.append({"family": family.strip(), "given": given.strip()} if given.strip() else {"family": val})
        elif tag in ("TI", "T1"):
            current["title"] = val
        elif tag in ("JO", "JF", "T2"):
            current["container-title"] = val
        elif tag in ("PY", "Y1"):
            ym = re.search(r"(\d{4})", val)
            if ym:
                current["issued"] = {"date-parts": [[int(ym.group(1))]]}
        elif tag == "VL":
            current["volume"] = val
        elif tag == "IS":
            current["issue"] = val
        elif tag == "SP":
            current["page"] = val
        elif tag == "EP" and "page" in current:
            current["page"] = f"{current['page']}-{val}"
        elif tag == "PB":
            current["publisher"] = val
        elif tag == "CY":
            current["publisher-place"] = val
        elif tag == "DO":
            current["DOI"] = val
        elif tag == "UR":
            current["URL"] = val
        elif tag == "ID":
            current["id"] = val
    flush()
    return items


def load_references(refs_path: Path) -> list[dict[str, Any]]:
    suffix = refs_path.suffix.lower()
    raw = refs_path.read_text(encoding="utf-8-sig")
    if suffix == ".json":
        data = json.loads(raw)
        if isinstance(data, dict) and "items" in data:
            return list(data["items"])
        if isinstance(data, list):
            return data
        raise ValueError(f"Unsupported JSON structure in {refs_path}")
    if suffix == ".bib":
        return _parse_bib_entries(raw)
    if suffix == ".ris":
        return _parse_ris_entries(raw)
    raise ValueError(f"Unsupported reference file extension: {suffix}")


# ---------------------------------------------------------------------------
# CSL Rendering
# ---------------------------------------------------------------------------


def detect_style_class(style_path: Path) -> str:
    tree = etree.parse(str(style_path))
    root = tree.getroot()
    return root.attrib.get("class", "note").strip().lower()


def parse_citation_group(inner: str) -> list[tuple[str, str | None]]:
    result: list[tuple[str, str | None]] = []
    for chunk in inner.split(";"):
        chunk = chunk.strip()
        m = CITE_ITEM_RE.match(chunk)
        if not m:
            result.append((chunk.lstrip("@"), None))  # unparsable: surfaces as MISSING_REF, never dropped
            continue
        key = m.group(1).strip()
        locator = m.group(2).strip() if m.group(2) else None
        result.append((key, locator))
    return result


def build_csl_engine(
    items: list[dict[str, Any]], style_path: Path
) -> tuple[CitationStylesBibliography, dict[str, dict[str, Any]]]:
    item_map = {str(it["id"]): it for it in items}
    csl_clean = [
        {k: v for k, v in it.items() if k not in ("mendeley_id", "uuid")}
        for it in items
    ]
    bib_source = CiteProcJSON(csl_clean)
    bib_style = CitationStylesStyle(str(style_path), validate=False)
    bibliography = CitationStylesBibliography(bib_style, bib_source, formatter.html)
    return bibliography, item_map


def html_to_markdown(fragment: str) -> str:
    text = re.sub(r"</?(?:span|div)[^>]*>", "", fragment)
    text = re.sub(r"<(i|em)>(.*?)</\1>", r"*\2*", text, flags=re.DOTALL)
    text = re.sub(r"<(b|strong)>(.*?)</\1>", r"**\2**", text, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def html_to_runs_spec(fragment: str) -> list[tuple[str, bool, bool]]:
    """Convert minimal HTML (<i>, <b>, plain) into (text, italic, bold) tuples."""
    cleaned = re.sub(r"</?(?:span|div)[^>]*>", "", fragment)
    tokens = re.split(r"(</?(?:i|em|b|strong)>)", cleaned, flags=re.IGNORECASE)
    runs: list[tuple[str, bool, bool]] = []
    italic = False
    bold = False
    for tok in tokens:
        low = tok.lower()
        if low in ("<i>", "<em>"):
            italic = True
        elif low in ("</i>", "</em>"):
            italic = False
        elif low in ("<b>", "<strong>"):
            bold = True
        elif low in ("</b>", "</strong>"):
            bold = False
        elif tok:
            txt = html.unescape(re.sub(r"<[^>]+>", "", tok))
            if txt:
                runs.append((txt, italic, bold))
    return runs


def process_citations(
    blocks: list[str],
    bibliography: CitationStylesBibliography,
    item_map: dict[str, dict[str, Any]],
) -> tuple[list[tuple[list[tuple[str, str | None]], str]], list[str], list[str]]:
    """Register all citation groups in order and render HTML strings.

    Returns:
      - occurrences: list of (parsed_items, rendered_html)
      - missing_refs: unique missing keys
      - cited_keys: unique found keys (in order of first appearance)
    """
    raw_groups: list[tuple[list[tuple[str, str | None]], Citation | None]] = []
    missing_refs: list[str] = []
    cited_keys: list[str] = []

    for block in blocks:
        for m in CITE_GROUP_RE.finditer(block):
            parsed = parse_citation_group(m.group(1))
            cit_items: list[CitationItem] = []
            for key, locator in parsed:
                if key in item_map:
                    if key not in cited_keys:
                        cited_keys.append(key)
                    if locator:
                        cit_items.append(CitationItem(key, locator=Locator("page", locator)))
                    else:
                        cit_items.append(CitationItem(key))
                else:
                    if key not in missing_refs:
                        missing_refs.append(key)
            if cit_items:
                cit = Citation(cit_items)
                bibliography.register(cit)
                raw_groups.append((parsed, cit))
            else:
                raw_groups.append((parsed, None))

    if cited_keys:
        bibliography.sort()

    occurrences: list[tuple[list[tuple[str, str | None]], str]] = []
    for parsed, cit in raw_groups:
        if cit is None:
            missing_label = ", ".join(k for k, _ in parsed)
            rendered = f"[MISSING_REF: {missing_label}]"
        else:
            rendered = tidy_html(str(bibliography.cite(cit, lambda _item: None)))
            missing_in_group = [k for k, _ in parsed if k not in item_map]
            if missing_in_group:
                rendered += f" [MISSING_REF: {', '.join(missing_in_group)}]"
        occurrences.append((parsed, rendered))

    return occurrences, missing_refs, cited_keys


def tidy_html(fragment: str) -> str:
    """Collapse the doubled period CSL suffixes leave after italic abbreviations (<i>loc. cit.</i>.)."""
    return re.sub(r"\.((?:</\w+>)+)\.(?!\.)", r".\1", fragment)


def render_bibliography(bibliography: CitationStylesBibliography) -> list[str]:
    return [tidy_html(str(e)) for e in bibliography.bibliography()]


# ---------------------------------------------------------------------------
# Word XML Helpers (Fonts, Footnotes Part, Hanging-Indent Bibliography)
# ---------------------------------------------------------------------------


def apply_run_font(run_el: Any, font_name: str, size_pt: float, italic: bool = False, bold: bool = False, superscript: bool = False) -> None:
    rPr = run_el.find(qn("w:rPr"))
    if rPr is None:
        rPr = OxmlElement("w:rPr")
        run_el.insert(0, rPr)
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
        rFonts.set(qn(f"w:{attr}"), font_name)
    half_pt = str(int(size_pt * 2))
    sz = rPr.find(qn("w:sz"))
    if sz is None:
        sz = OxmlElement("w:sz")
        rPr.append(sz)
    sz.set(qn("w:val"), half_pt)
    szCs = rPr.find(qn("w:szCs"))
    if szCs is None:
        szCs = OxmlElement("w:szCs")
        rPr.append(szCs)
    szCs.set(qn("w:val"), half_pt)
    if italic and rPr.find(qn("w:i")) is None:
        rPr.append(OxmlElement("w:i"))
    if bold and rPr.find(qn("w:b")) is None:
        rPr.append(OxmlElement("w:b"))
    if superscript:
        vert = rPr.find(qn("w:vertAlign"))
        if vert is None:
            vert = OxmlElement("w:vertAlign")
            rPr.append(vert)
        vert.set(qn("w:val"), "superscript")


def make_run_element(text: str, font_name: str, size_pt: float, italic: bool = False, bold: bool = False, superscript: bool = False) -> etree._Element:
    r = OxmlElement("w:r")
    apply_run_font(r, font_name, size_pt, italic=italic, bold=bold, superscript=superscript)
    t = OxmlElement("w:t")
    if text.startswith(" ") or text.endswith(" "):
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    r.append(t)
    return r


def make_footnote_ref_element(footnote_id: int, font_name: str, size_pt: float) -> etree._Element:
    r = OxmlElement("w:r")
    apply_run_font(r, font_name, size_pt, superscript=True)
    ref = OxmlElement("w:footnoteReference")
    ref.set(qn("w:id"), str(footnote_id))
    r.append(ref)
    return r


def _is_block_prefix(text: str, pos: int) -> bool:
    """True when only a list, heading, quote, or table marker precedes pos on its line."""
    return re.fullmatch(r"\s*(?:\d+[.)]|[-*+>|#]+)?\s*", text[text.rfind("\n", 0, pos) + 1 : pos]) is not None


def normalize_note_punctuation(text: str) -> str:
    """Note styles: marker follows the sentence punctuation and closing quote with no space."""

    def fix(m: re.Match[str]) -> str:
        if _is_block_prefix(text, m.start("cite")):
            return m.group(0)
        before, cite, after = m.group("before"), m.group("cite"), m.group("after")
        if after and re.search(rf"[.?!]{CLOSING_QUOTES}*$", before):
            after = ""  # sentence already closed before the marker
        return f"{before}{after}{cite}"

    return re.sub(rf"(?P<before>[^\s\[|]*)[ \t]*(?P<cite>{CITE})(?P<after>(?:[.?!](?![.\w]))?)", fix, text)


def normalize_intext_punctuation(text: str) -> str:
    """In-text styles: marker precedes the sentence period, with one leading space."""

    def fix(m: re.Match[str]) -> str:
        if _is_block_prefix(text, m.start("cite")):
            return m.group(0)
        end, quotes, cite, after = m.group("end"), m.group("quotes"), m.group("cite"), m.group("after")
        if quotes and end in ("?", "!"):
            return f"{end}{quotes} {cite}{after}"  # quoted question keeps its own mark
        if not after and not re.match(r"[ \t]*(?:$|\n)|[ \t]+[^a-z\s]", text[m.end() :]):
            return f"{end}{quotes} {cite}"  # abbreviation such as "et al.", not a sentence end
        return f"{quotes} {cite}{after or end}"

    text = re.sub(rf"(?<!\.)(?P<end>[.?!])(?P<quotes>{CLOSING_QUOTES}*)[ \t]*(?P<cite>{CITE})(?P<after>[.?!]?)", fix, text)
    return re.sub(rf"([\w”\"’'»)])({CITE})", r"\1 \2", text)


def build_csl_citation_json(
    parsed_items: list[tuple[str, str | None]],
    item_map: dict[str, dict[str, Any]],
    plain_citation: str,
    note_index: int = 0,
) -> str:
    cit_items: list[dict[str, Any]] = []
    for idx, (key, locator) in enumerate(parsed_items, start=1):
        raw = item_map.get(key)
        if not raw:
            continue
        item_label = f"ITEM-{idx}"
        # Stable fallback: Cite-O-Matic must see one document per source, not one per citation.
        doc_uuid = str(
            raw.get("mendeley_id")
            or raw.get("uuid")
            or uuid.uuid5(uuid.NAMESPACE_URL, str(raw.get("DOI") or f"{key}|{raw.get('title', '')}").lower())
        )
        item_data = {k: v for k, v in raw.items() if k not in ("mendeley_id", "uuid")}
        item_data["id"] = item_label
        if "author" in item_data and isinstance(item_data["author"], list):
            norm_authors = []
            for a in item_data["author"]:
                if isinstance(a, dict):
                    norm_authors.append({
                        "dropping-particle": a.get("dropping-particle", ""),
                        "family": a.get("family", ""),
                        "given": a.get("given", ""),
                        "non-dropping-particle": a.get("non-dropping-particle", ""),
                        "parse-names": bool(a.get("parse-names", False)),
                        "suffix": a.get("suffix", ""),
                    })
            item_data["author"] = norm_authors
        entry: dict[str, Any] = {
            "id": item_label,
            "itemData": item_data,
            "uris": [f"http://www.mendeley.com/documents/?uuid={doc_uuid}"],
        }
        if locator:
            entry["locator"] = locator
            entry["label"] = "page"
        cit_items.append(entry)
    payload = {
        "citationItems": cit_items,
        "mendeley": {
            "formattedCitation": plain_citation,
            "plainTextFormattedCitation": plain_citation,
            "previouslyFormattedCitation": plain_citation,
        },
        "properties": {
            "noteIndex": note_index,
        },
        "schema": "https://github.com/citation-style-language/schema/raw/master/csl-citation.json",
    }
    return "ADDIN CSL_CITATION " + json.dumps(payload, ensure_ascii=False)


def get_csl_style_id(style_path: Path) -> str:
    try:
        tree = etree.parse(str(style_path))
        root = tree.getroot()
        ns = {"csl": "http://purl.org/net/xbiblio/csl"}
        id_el = root.find("csl:info/csl:id", ns)
        if id_el is not None and id_el.text:
            return id_el.text.strip()
    except Exception:
        pass
    return "http://www.zotero.org/styles/chicago-shortened-notes-bibliography"


def build_mendeley_custom_props_xml(user_id: str, style_id: str, existing: bytes | None = None) -> bytes:
    cp_ns = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"
    vt_ns = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
    fmtid = "{D5CDD505-2E9C-101B-9397-08002B2CF9AE}"
    root = (
        etree.fromstring(existing)
        if existing
        else etree.Element(f"{{{cp_ns}}}Properties", nsmap={None: cp_ns, "vt": vt_ns})
    )
    props = [
        ("Mendeley Document_1", "True"),
        ("Mendeley Unique User Id_1", user_id or str(uuid.uuid4())),
        ("Mendeley Citation Style_1", style_id),
    ]
    names = {name for name, _ in props}
    for old in [el for el in root if el.get("name") in names]:
        root.remove(old)
    first_pid = max([1, *(int(el.get("pid", "1")) for el in root)]) + 1
    for pid, (name, val) in enumerate(props, start=first_pid):
        el = etree.SubElement(root, f"{{{cp_ns}}}property", fmtid=fmtid, pid=str(pid), name=name)
        lp = etree.SubElement(el, f"{{{vt_ns}}}lpwstr")
        lp.text = val
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def attach_custom_props_part(doc: Any, user_id: str, style_id: str) -> None:
    """Add the Mendeley properties, keeping any custom properties the document already has."""
    rel_type = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/custom-properties"
    content_type = "application/vnd.openxmlformats-officedocument.custom-properties+xml"
    pkg = doc.part.package
    for rel in list(pkg.rels.values()):
        if rel.reltype == rel_type:
            rel.target_part._blob = build_mendeley_custom_props_xml(user_id, style_id, rel.target_part.blob)
            return
    part = Part(PackURI("/docProps/custom.xml"), content_type, build_mendeley_custom_props_xml(user_id, style_id), pkg)
    pkg.relate_to(part, rel_type)


def make_fldchar_run(fld_type: str) -> etree._Element:
    r = OxmlElement("w:r")
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), fld_type)
    r.append(fc)
    return r


def make_instr_text_run(instr_text: str) -> etree._Element:
    r = OxmlElement("w:r")
    it = OxmlElement("w:instrText")
    it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    it.text = instr_text
    r.append(it)
    return r


def append_word_field(parent_el: etree._Element, result_elements: list[etree._Element], instr_text: str) -> None:
    parent_el.append(make_fldchar_run("begin"))
    parent_el.append(make_instr_text_run(instr_text))
    parent_el.append(make_fldchar_run("separate"))
    for el in result_elements:
        parent_el.append(el)
    parent_el.append(make_fldchar_run("end"))


def build_footnotes_xml(
    notes: list[tuple[int, str, str | None]],
    font_name: str,
    size_pt: float = 10.0,
) -> bytes:
    root = etree.Element(
        qn("w:footnotes"),
        nsmap={
            "w": W_NS,
            "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        },
    )
    # Standard Word separators (id -1 and 0)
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

    for fid, html_text, csl_instr in notes:
        fn = etree.SubElement(root, qn("w:footnote"))
        fn.set(qn("w:id"), str(fid))
        p = etree.SubElement(fn, qn("w:p"))
        pPr = etree.SubElement(p, qn("w:pPr"))
        spacing = etree.SubElement(pPr, qn("w:spacing"))
        spacing.set(qn("w:after"), "0")
        spacing.set(qn("w:line"), "240")
        spacing.set(qn("w:lineRule"), "auto")

        # Footnote number mark
        r_mark = etree.SubElement(p, qn("w:r"))
        apply_run_font(r_mark, font_name, size_pt, superscript=True)
        etree.SubElement(r_mark, qn("w:footnoteRef"))
        p.append(make_run_element(" ", font_name, size_pt))

        runs = [
            make_run_element(txt, font_name, size_pt, italic=ital, bold=bold)
            for txt, ital, bold in html_to_runs_spec(html_text)
        ]
        if csl_instr:
            append_word_field(p, runs, csl_instr)
        else:
            for r_el in runs:
                p.append(r_el)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def count_existing_footnotes(doc: Any) -> int:
    for rel in doc.part.rels.values():
        if rel.reltype == FOOTNOTE_REL_TYPE:
            root = etree.fromstring(rel.target_part.blob)
            return sum(int(fn.get(qn("w:id"), "0")) > 0 for fn in root.findall(qn("w:footnote")))
    return 0


def attach_footnotes_part(doc: Any, footnotes_xml: bytes) -> None:
    doc_part = doc.part
    for rel in list(doc_part.rels.values()):
        if rel.reltype == FOOTNOTE_REL_TYPE:
            rel.target_part._blob = footnotes_xml  # only separators here: callers reject real footnotes
            return
    part = Part(PackURI("/word/footnotes.xml"), FOOTNOTE_CONTENT_TYPE, footnotes_xml, doc_part.package)
    doc_part.relate_to(part, FOOTNOTE_REL_TYPE)


def append_bibliography_docx(
    doc: Any,
    bib_entries_html: list[str],
    bib_title: str,
    font_name: str,
    body_size_pt: float = 12.0,
    word_field: str = "none",
) -> None:
    if not bib_entries_html:
        return
    h = doc.add_heading(bib_title, level=1)
    for run in h.runs:
        apply_run_font(run._element, font_name, body_size_pt + 2, bold=True)

    for idx, entry_html in enumerate(bib_entries_html):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.left_indent = Cm(1.0)
        pf.first_line_indent = Cm(-1.0)
        pf.space_after = Pt(6)
        pf.line_spacing = 1.15
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        if word_field == "csl" and idx == 0:
            p._p.append(make_fldchar_run("begin"))
            p._p.append(make_instr_text_run("ADDIN Mendeley Bibliography CSL_BIBLIOGRAPHY "))
            p._p.append(make_fldchar_run("separate"))
        for txt, ital, bold in html_to_runs_spec(entry_html):
            p._p.append(make_run_element(txt, font_name, body_size_pt, italic=ital, bold=bold))
        if word_field == "csl" and idx == len(bib_entries_html) - 1:
            p._p.append(make_fldchar_run("end"))


def populate_paragraph_with_citations(
    p: Any,
    text: str,
    occurrences_iter: Any,
    is_note_style: bool,
    font_name: str,
    body_size_pt: float,
    notes_out: list[tuple[int, str, str | None]],
    next_fid: list[int],
    word_field: str = "none",
    item_map: dict[str, dict[str, Any]] | None = None,
    code: list[str] | None = None,
) -> int:
    """Replace [@...] markers in text and append runs / footnoteReference elements to paragraph p."""
    if is_note_style:
        text = normalize_note_punctuation(text)
    else:
        text = normalize_intext_punctuation(text)
    pos = 0
    replaced = 0

    def emit_plain(seg: str) -> None:
        if not seg:
            return
        tokens = re.split("(\\*\\*[^*]+\\*\\*|\\*[^*]+\\*|\ue000\\d+\ue001)", seg)
        for tok in tokens:
            if not tok:
                continue
            if CODE_TOKEN_RE.fullmatch(tok):
                p._p.append(make_run_element(restore_code(tok, code or []).strip("`"), "Consolas", body_size_pt))
                continue
            tok = restore_code(tok, code or [])
            if tok.startswith("**") and tok.endswith("**"):
                p._p.append(make_run_element(tok[2:-2], font_name, body_size_pt, bold=True))
            elif tok.startswith("*") and tok.endswith("*"):
                p._p.append(make_run_element(tok[1:-1], font_name, body_size_pt, italic=True))
            else:
                p._p.append(make_run_element(tok, font_name, body_size_pt))

    for m in CITE_GROUP_RE.finditer(text):
        emit_plain(text[pos : m.start()])
        parsed, rendered_html = next(occurrences_iter)
        replaced += 1
        plain_txt = html_to_markdown(rendered_html).replace("*", "")
        # A group with no resolvable source stays plain text instead of an empty Mendeley field.
        use_field = word_field == "csl" and any(key in (item_map or {}) for key, _ in parsed)
        if is_note_style:
            fid = next_fid[0]
            next_fid[0] += 1
            csl_instr = (
                build_csl_citation_json(parsed, item_map or {}, plain_txt, note_index=fid)
                if use_field
                else None
            )
            notes_out.append((fid, rendered_html, csl_instr))
            ref_el = make_footnote_ref_element(fid, font_name, body_size_pt)
            # Cite-O-Matic expects ADDIN CSL_CITATION inside footnotes.xml, not around the reference mark.
            p._p.append(ref_el)
        else:
            run_els = [
                make_run_element(txt, font_name, body_size_pt, italic=ital, bold=bold)
                for txt, ital, bold in html_to_runs_spec(rendered_html)
            ]
            if use_field:
                instr = build_csl_citation_json(parsed, item_map or {}, plain_txt, note_index=0)
                append_word_field(p._p, run_els, instr)
            else:
                for el in run_els:
                    p._p.append(el)
        pos = m.end()
    emit_plain(text[pos:])
    return replaced


# ---------------------------------------------------------------------------
# Modes: md-only, hybrid, docx-only
# ---------------------------------------------------------------------------


def render_markdown_output(
    md_text: str,
    code: list[str],
    occurrences: list[tuple[list[tuple[str, str | None]], str]],
    bib_entries_html: list[str],
    is_note_style: bool,
    bib_title: str,
) -> str:
    if is_note_style:
        md_text = normalize_note_punctuation(md_text)
    else:
        md_text = normalize_intext_punctuation(md_text)
    occ_iter = iter(occurrences)
    footnotes: list[tuple[int, str]] = []
    fn_counter = 1

    def repl(_m: re.Match[str]) -> str:
        nonlocal fn_counter
        _parsed, rendered_html = next(occ_iter)
        if is_note_style:
            num = fn_counter
            fn_counter += 1
            footnotes.append((num, html_to_markdown(rendered_html)))
            return f"[^{num}]"
        return html_to_markdown(rendered_html)

    body = restore_code(CITE_GROUP_RE.sub(repl, md_text), code).rstrip()
    parts = [body]
    if footnotes:
        parts.append("\n\n---\n")
        parts.append("\n".join(f"[^{n}]: {t}" for n, t in footnotes))
    if bib_entries_html:
        parts.append(f"\n\n## {bib_title}\n")
        parts.append("\n\n".join(html_to_markdown(e) for e in bib_entries_html))
    return "\n".join(parts).rstrip() + "\n"


def build_docx_from_markdown(
    md_text: str,
    code: list[str],
    occurrences: list[tuple[list[tuple[str, str | None]], str]],
    bib_entries_html: list[str],
    is_note_style: bool,
    bib_title: str,
    font_name: str,
    out_docx: Path,
    word_field: str = "none",
    item_map: dict[str, dict[str, Any]] | None = None,
    mendeley_user_id: str = "",
    style_id: str = "",
) -> tuple[int, int]:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(3.0)
    section.right_margin = Cm(2.5)

    occ_iter = iter(occurrences)
    notes: list[tuple[int, str, str | None]] = []
    next_fid = [1]
    replaced_count = 0

    for raw_line in md_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        token = CODE_TOKEN_RE.fullmatch(line)
        if token and code[int(token.group(1))].lstrip().startswith(("```", "~~~")):
            for code_line in code[int(token.group(1))].strip().splitlines()[1:-1]:
                doc.add_paragraph()._p.append(make_run_element(code_line or " ", "Consolas", 10.0))
            continue
        hm = re.match(r"^(#{1,4})\s+(.*)$", line)
        if hm:
            lvl = len(hm.group(1))
            p = doc.add_heading("", level=min(lvl, 4))
            replaced_count += populate_paragraph_with_citations(
                p, hm.group(2).strip(), occ_iter, is_note_style, font_name, 14.0 if lvl == 1 else 12.0, notes, next_fid, word_field, item_map, code
            )
            for r in p.runs:
                apply_run_font(r._element, font_name, 14.0 if lvl == 1 else 12.0, bold=True)
        else:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.5
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            replaced_count += populate_paragraph_with_citations(
                p, line, occ_iter, is_note_style, font_name, 12.0, notes, next_fid, word_field, item_map, code
            )

    if is_note_style and notes:
        attach_footnotes_part(doc, build_footnotes_xml(notes, font_name))

    append_bibliography_docx(doc, bib_entries_html, bib_title, font_name, word_field=word_field)
    if word_field == "csl":
        attach_custom_props_part(doc, mendeley_user_id, style_id)
    out_docx.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_docx))
    return replaced_count, len(notes)


def inject_citations_into_docx(
    in_docx: Path,
    bibliography: CitationStylesBibliography,
    item_map: dict[str, dict[str, Any]],
    is_note_style: bool,
    bib_title: str,
    font_name: str,
    out_docx: Path,
    word_field: str = "none",
    mendeley_user_id: str = "",
    style_id: str = "",
) -> tuple[int, int, list[str], list[str], int, int, int, int]:
    doc = Document(str(in_docx))
    if is_note_style and count_existing_footnotes(doc):
        raise ValueError(
            "input .docx already has footnotes; injecting new ones would overwrite them. "
            "Use an in-text style, or work from Markdown with --mode hybrid"
        )
    flattened = 0
    texts = [p.text for p in doc.paragraphs]
    occurrences, missing_refs, cited_keys = process_citations(texts, bibliography, item_map)
    bib_entries_html = render_bibliography(bibliography) if cited_keys else []

    occ_iter = iter(occurrences)
    notes: list[tuple[int, str, str | None]] = []
    next_fid = [1]
    replaced_count = 0

    for p in doc.paragraphs:
        if not CITE_GROUP_RE.search(p.text):
            continue
        original_text = p.text
        flattened += len([c for c in p._p if c.tag != qn("w:pPr")]) > 1
        for child in list(p._p):
            if child.tag != qn("w:pPr"):
                p._p.remove(child)
        replaced_count += populate_paragraph_with_citations(
            p, original_text, occ_iter, is_note_style, font_name, 12.0, notes, next_fid, word_field, item_map
        )

    if is_note_style and notes:
        attach_footnotes_part(doc, build_footnotes_xml(notes, font_name))

    append_bibliography_docx(doc, bib_entries_html, bib_title, font_name, word_field=word_field)
    if word_field == "csl":
        attach_custom_props_part(doc, mendeley_user_id, style_id)
    out_docx.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_docx))
    # Table cells are not rewritten, so any marker left there must fail the gate instead of passing silently.
    leftover = len(UNPARSED_RE.findall("\n".join("".join(p.itertext(qn("w:t"))) for p in doc.element.body.iter(qn("w:p")))))
    return replaced_count, len(notes), missing_refs, cited_keys, len(bib_entries_html), flattened, leftover, expected_field_count(occurrences, item_map)


# ---------------------------------------------------------------------------
# Verification Gate
# ---------------------------------------------------------------------------


def verify_docx_integrity(docx_path: Path, expected_footnotes: int | None, expected_fields: int | None) -> tuple[bool, int, str, dict[str, int]]:
    stats = {"csl_field_count": 0, "bib_field_count": 0}
    try:
        _ = Document(str(docx_path))
        with zipfile.ZipFile(docx_path, "r") as zf:
            xml_fn_count = 0
            if "word/footnotes.xml" in zf.namelist():
                fn_root = etree.fromstring(zf.read("word/footnotes.xml"))
                for fn in fn_root.findall(qn("w:footnote")):
                    fid = int(fn.attrib.get(qn("w:id"), "0"))
                    if fid > 0:
                        xml_fn_count += 1
                for instr in fn_root.findall(".//" + qn("w:instrText")):
                    t = instr.text or ""
                    if "ADDIN CSL_CITATION" in t:
                        stats["csl_field_count"] += 1
            doc_root = etree.fromstring(zf.read("word/document.xml"))
            ref_count = len(doc_root.findall(".//" + qn("w:footnoteReference")))
            for instr in doc_root.findall(".//" + qn("w:instrText")):
                t = instr.text or ""
                if "ADDIN CSL_CITATION" in t:
                    stats["csl_field_count"] += 1
                if "ADDIN Mendeley Bibliography CSL_BIBLIOGRAPHY" in t:
                    stats["bib_field_count"] += 1
            has_props = "docProps/custom.xml" in zf.namelist() and b"Mendeley Document_1" in zf.read("docProps/custom.xml")
        if expected_fields is not None and (stats["csl_field_count"] != expected_fields or not has_props):
            return False, xml_fn_count, f"field mismatch: {stats} expected={expected_fields} mendeley_props={has_props}", stats
        if expected_fields and stats["bib_field_count"] != 1:
            return False, xml_fn_count, "bibliography field missing", stats
        if expected_footnotes is not None and (xml_fn_count != expected_footnotes or ref_count != expected_footnotes):
            return False, xml_fn_count, f"mismatch xml_footnotes={xml_fn_count} body_refs={ref_count} expected={expected_footnotes}", stats
        return True, xml_fn_count, "ok", stats
    except Exception as exc:
        return False, 0, str(exc), stats


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def load_saved_mendeley_profile() -> dict[str, str]:
    try:
        data = json.loads(MENDELEY_PROFILE.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def expected_field_count(occurrences: list[tuple[list[tuple[str, str | None]], str]], item_map: dict[str, Any]) -> int:
    return sum(any(key in item_map for key, _ in parsed) for parsed, _ in occurrences)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="CSL citation & footnote engine (Mendeley, Zotero, .bib, .ris, CSL-JSON)")
    parser.add_argument("--input", required=True, type=Path, help="Input .md or .docx file")
    parser.add_argument("--refs", required=True, type=Path, help="Reference library (.bib, .ris, or CSL-JSON .json)")
    parser.add_argument("--style", type=Path, default=DEFAULT_STYLE, help="CSL 1.0 file, or the name of a bundled style")
    parser.add_argument("--mode", choices=["hybrid", "md-only", "docx-only"], default="hybrid")
    parser.add_argument("--out", type=Path, help="Output path (.docx for hybrid/docx-only, .md for md-only)")
    parser.add_argument("--md-out", type=Path, help="Resolved Markdown path in hybrid mode")
    parser.add_argument("--bib-title", default="Daftar Pustaka", help="Bibliography section heading")
    parser.add_argument("--font", default="Times New Roman", help="Word font family")
    parser.add_argument(
        "--word-field",
        choices=["none", "csl"],
        default="none",
        help="none: plain native footnotes/text. csl: live fields for Mendeley Desktop (Cite-O-Matic)",
    )
    parser.add_argument("--mendeley-user-id", default="", help="Mendeley Unique User Id_1 (default: saved profile)")
    parser.add_argument("--mendeley-style-id", default="", help="Mendeley Citation Style_1 URI (default: the style's own id)")
    parser.add_argument("--strict", action="store_true", help="Exit 3 on missing refs, orphans, or unparsed markers")
    args = parser.parse_args()

    if not args.style.exists() and (DEFAULT_STYLE.parent / args.style.name).exists():
        args.style = DEFAULT_STYLE.parent / args.style.name
    for label, path in (("input", args.input), ("refs", args.refs), ("style", args.style)):
        if not path.is_file():
            print(f"ERROR: {label} not found: {path}", file=sys.stderr)
            return 1
    if (args.input.suffix.lower() == ".docx") != (args.mode == "docx-only"):
        print("ERROR: use --mode docx-only for .docx input, and hybrid or md-only for .md input", file=sys.stderr)
        return 1
    outputs = [p.resolve() for p in (args.out, args.md_out) if p]
    if args.input.resolve() in outputs or args.refs.resolve() in outputs:
        print("ERROR: output path would overwrite the input or reference file", file=sys.stderr)
        return 1

    try:
        items = load_references(args.refs)
    except (ValueError, OSError) as exc:
        print(f"ERROR: cannot read refs: {exc}", file=sys.stderr)
        return 1
    ids = [str(it.get("id", "")) for it in items]
    duplicates = sorted({i for i in ids if not i or ids.count(i) > 1})
    if duplicates:
        print(f"ERROR: duplicate or empty citation keys in {args.refs.name}: {duplicates}", file=sys.stderr)
        return 1

    style_class = detect_style_class(args.style)
    is_note_style = style_class == "note"
    bibliography, item_map = build_csl_engine(items, args.style)
    style_id = args.mendeley_style_id or get_csl_style_id(args.style)
    csl_fields = args.word_field == "csl"

    report: dict[str, Any] = {
        "mode": args.mode,
        "style": args.style.name,
        "style_class": style_class,
        "word_field": args.word_field,
        "refs_loaded": len(items),
    }
    mendeley_user_id = args.mendeley_user_id.strip()
    if csl_fields:
        source = "cli"
        if not mendeley_user_id:
            mendeley_user_id = str(load_saved_mendeley_profile().get("mendeley_user_id", "")).strip()
            source = "profile" if mendeley_user_id else "generated"
        report["mendeley_user_id_source"] = source

    ok = True
    if args.mode == "docx-only":
        out_docx = args.out or args.input.with_name(f"{args.input.stem}_cited.docx")
        try:
            replaced, fn_count, missing_refs, cited_keys, bib_count, flattened, unparsed, fields = inject_citations_into_docx(
                args.input,
                bibliography,
                item_map,
                is_note_style,
                args.bib_title,
                args.font,
                out_docx,
                args.word_field,
                mendeley_user_id,
                style_id,
            )
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        report["output_docx"] = str(out_docx)
        if flattened:
            report["warning"] = (
                f"{flattened} cited paragraph(s) were rebuilt as plain text; "
                "check bold, italic, hyperlinks, and RTL runs against the original"
            )
        ok, xml_fn, msg, fstats = verify_docx_integrity(out_docx, fn_count if is_note_style else None, fields if csl_fields else None)
        report.update({"footnotes_xml_count": xml_fn, "docx_check": msg, **fstats})
    else:
        md_text, code = mask_code(args.input.read_text(encoding="utf-8-sig"))
        md_text = CITE_GROUP_RE.sub(lambda m: re.sub(r"\s+", " ", m.group(0)), md_text)
        occurrences, missing_refs, cited_keys = process_citations([md_text], bibliography, item_map)
        bib_entries_html = render_bibliography(bibliography) if cited_keys else []
        bib_count, replaced = len(bib_entries_html), len(occurrences)
        unparsed = len(UNPARSED_RE.findall(CITE_GROUP_RE.sub("", md_text)))

        out_docx = args.out or args.input.with_suffix(".docx")
        if args.mode == "md-only":
            out_md = args.out or args.input.with_name(f"{args.input.stem}_cited.md")
        else:
            out_md = args.md_out or out_docx.with_name(f"{out_docx.stem}_resolved.md")
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(
            render_markdown_output(md_text, code, occurrences, bib_entries_html, is_note_style, args.bib_title),
            encoding="utf-8",
        )
        report["output_md"] = str(out_md)
        if args.mode == "hybrid":
            replaced, fn_count = build_docx_from_markdown(
                md_text,
                code,
                occurrences,
                bib_entries_html,
                is_note_style,
                args.bib_title,
                args.font,
                out_docx,
                args.word_field,
                item_map,
                mendeley_user_id,
                style_id,
            )
            expected = expected_field_count(occurrences, item_map) if csl_fields else None
            ok, xml_fn, msg, fstats = verify_docx_integrity(out_docx, fn_count if is_note_style else 0, expected)
            report.update({"output_docx": str(out_docx), "footnotes_xml_count": xml_fn, "docx_check": msg, **fstats})

    report.update({
        "cite_markers_body": replaced,
        "unique_cited_keys": len(cited_keys),
        "bibliography_entries": bib_count,
        "missing_refs": missing_refs,
        "unparsed_markers": unparsed,
    })
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not ok:
        return 2
    if args.strict and (missing_refs or unparsed or len(cited_keys) != bib_count):
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
