#!/usr/bin/env python3
"""Sync polished Markdown body paragraphs into an existing DOCX safely.

Stdlib-only helper for /sitaka-polish. Preserves original page setup, styles,
fonts, inline bold/italic runs, superscript [N] footnote markers, <w:br/>
numbered-list grouping, and the exact <w:document ...> XML namespace header.
"""

from __future__ import annotations

import argparse
import copy
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
NS = {"w": W_NS}
INLINE_RE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|\[\^\d+\])")


def get_text(p: ET.Element) -> str:
    return "".join(t.text or "" for t in p.findall(".//w:t", NS))


def parse_md_inline(text: str) -> list[tuple[str, bool, bool, bool]]:
    """Return list of (segment, bold, italic, superscript)."""
    tokens: list[tuple[str, bool, bool, bool]] = []
    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            tokens.append((text[pos : m.start()], False, False, False))
        tok = m.group(0)
        if tok.startswith("**") and tok.endswith("**"):
            tokens.append((tok[2:-2], True, False, False))
        elif tok.startswith("*") and tok.endswith("*"):
            tokens.append((tok[1:-1], False, True, False))
        else:
            tokens.append((f"[{tok[2:-1]}]", True, False, True))
        pos = m.end()
    if pos < len(text):
        tokens.append((text[pos:], False, False, False))
    return tokens


def set_bool_tag(rpr: ET.Element, tag: str, enabled: bool) -> None:
    el = rpr.find(f"{{{W_NS}}}{tag}")
    if el is None:
        el = ET.SubElement(rpr, f"{{{W_NS}}}{tag}")
    if enabled:
        el.attrib.pop(f"{{{W_NS}}}val", None)
    else:
        el.set(f"{{{W_NS}}}val", "0")


def rebuild_paragraph(p: ET.Element, md_lines: list[str], is_heading: bool) -> None:
    runs = p.findall(f"{{{W_NS}}}r")
    base_rpr: ET.Element | None = None
    sup_rpr: ET.Element | None = None
    for r in runs:
        rpr = r.find(f"{{{W_NS}}}rPr")
        if rpr is None:
            continue
        va = rpr.find(f"{{{W_NS}}}vertAlign")
        if va is not None and va.get(f"{{{W_NS}}}val") == "superscript":
            if sup_rpr is None:
                sup_rpr = copy.deepcopy(rpr)
        elif base_rpr is None:
            base_rpr = copy.deepcopy(rpr)
    for r in runs:
        p.remove(r)

    for line_idx, md_text in enumerate(md_lines):
        if line_idx > 0:
            br_r = ET.SubElement(p, f"{{{W_NS}}}r")
            ET.SubElement(br_r, f"{{{W_NS}}}br")
        clean = re.sub(r"^#+\s*", "", md_text).strip()
        for seg, is_b, is_i, is_sup in parse_md_inline(clean):
            if not seg:
                continue
            r = ET.SubElement(p, f"{{{W_NS}}}r")
            if is_sup and sup_rpr is not None:
                rpr: ET.Element | None = copy.deepcopy(sup_rpr)
            elif base_rpr is not None:
                rpr = copy.deepcopy(base_rpr)
                if is_heading:
                    set_bool_tag(rpr, "b", True)
                    set_bool_tag(rpr, "i", False)
                else:
                    set_bool_tag(rpr, "b", is_b)
                    set_bool_tag(rpr, "i", is_i)
                if is_sup:
                    va = ET.SubElement(rpr, f"{{{W_NS}}}vertAlign")
                    va.set(f"{{{W_NS}}}val", "superscript")
            else:
                rpr = None
            if rpr is not None:
                r.append(rpr)
            t = ET.SubElement(r, f"{{{W_NS}}}t")
            t.set(f"{{{XML_NS}}}space", "preserve")
            t.text = seg


def load_md_entries(
    md_path: Path, start: str | None, end: str | None, group_lists: bool
) -> list[tuple[str, list[str]]]:
    text = md_path.read_text(encoding="utf-8")
    if end:
        for line in text.splitlines():
            if re.sub(r"^#+\s*", "", line.strip()).startswith(end):
                text = text.split(line, 1)[0]
                break

    entries: list[tuple[str, list[str]]] = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s == "---" or s.startswith("[^") or s.startswith("### Catatan"):
            continue
        if s.startswith(">"):
            s = s.lstrip(">").strip()
        if s.startswith("## "):
            entries.append(("h2", [s]))
        elif s.startswith("# "):
            entries.append(("h1", [s]))
        elif group_lists and re.match(r"^1\.\s", s):
            entries.append(("list", [s]))
        elif group_lists and re.match(r"^\d+\.\s", s) and entries and entries[-1][0] == "list":
            entries[-1][1].append(s)
        else:
            entries.append(("p", [s]))

    if start:
        for idx, (_, lines) in enumerate(entries):
            head = re.sub(r"^#+\s*", "", lines[0]).strip()
            if head.startswith(start):
                return entries[idx:]
        raise ValueError(f"Start heading not found in Markdown: {start!r}")
    return entries


def extract_xml_header(xml_bytes: bytes) -> str:
    xml_text = xml_bytes.decode("utf-8")
    m = re.match(r"(<\?xml[^>]*\?>\s*<w:document[^>]*>)", xml_text)
    if not m:
        raise ValueError("Could not locate <w:document> opening tag in source DOCX")
    return m.group(1)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync polished Markdown body paragraphs into a copy of a DOCX safely."
    )
    parser.add_argument("orig_docx", type=Path, help="Source .docx file (never modified)")
    parser.add_argument("polished_md", type=Path, help="Polished .md file")
    parser.add_argument("out_docx", type=Path, help="Output .docx path")
    parser.add_argument("--start", default=None, help="First body heading prefix to sync")
    parser.add_argument("--end", default=None, help="Heading prefix where notes/references begin")
    parser.add_argument("--dry-run", action="store_true", help="Verify alignment without writing output")
    args = parser.parse_args()

    if args.orig_docx.resolve() == args.out_docx.resolve():
        print("ERROR: Refusing to overwrite source DOCX. Use a *-polished.docx path.", file=sys.stderr)
        return 2

    ET.register_namespace("w", W_NS)
    with zipfile.ZipFile(args.orig_docx, "r") as zin:
        doc_bytes = zin.read("word/document.xml")
        orig_header = extract_xml_header(doc_bytes)
        root = ET.fromstring(doc_bytes)
        all_ps = root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")

        start_idx = 0
        if args.start:
            matches = [i for i, p in enumerate(all_ps) if get_text(p).strip().startswith(args.start)]
            if not matches:
                print(f"ERROR: Start prefix not found in DOCX: {args.start!r}", file=sys.stderr)
                return 2
            start_idx = matches[0]

        end_idx = len(all_ps)
        if args.end:
            matches = [
                i for i, p in enumerate(all_ps[start_idx:], start_idx) if get_text(p).strip().startswith(args.end)
            ]
            if not matches:
                print(f"ERROR: End prefix not found in DOCX: {args.end!r}", file=sys.stderr)
                return 2
            end_idx = matches[0]

        docx_body_ps = [
            p for p in all_ps[start_idx:end_idx] if get_text(p).strip() and get_text(p).strip() != "---"
        ]

        # Try ungrouped list alignment first, then grouped (<w:br/>) list alignment
        md_entries = load_md_entries(args.polished_md, args.start, args.end, group_lists=False)
        mode = "ungrouped"
        if len(md_entries) != len(docx_body_ps):
            grouped = load_md_entries(args.polished_md, args.start, args.end, group_lists=True)
            if len(grouped) == len(docx_body_ps):
                md_entries = grouped
                mode = "grouped(<w:br/>)"

        print(f"Alignment ({mode}): DOCX={len(docx_body_ps)} paragraphs, MD={len(md_entries)} entries")
        if len(docx_body_ps) != len(md_entries):
            print("ERROR: Paragraph count mismatch. Inspect before syncing.", file=sys.stderr)
            return 1

        if args.dry_run:
            print("DRY RUN OK: Paragraph counts match 1:1. No file written.")
            return 0

        for p, (kind, lines) in zip(docx_body_ps, md_entries):
            rebuild_paragraph(p, lines, is_heading=(kind in ("h1", "h2")))

        raw_new = ET.tostring(root, xml_declaration=True, encoding="UTF-8").decode("utf-8")
        fixed_xml = re.sub(r"^<\?xml[^>]*\?>\s*<w:document[^>]*>", orig_header, raw_new, count=1)
        fixed_bytes = fixed_xml.encode("utf-8")
        ET.fromstring(fixed_bytes)

        args.out_docx.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.out_docx, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                zout.writestr(item, fixed_bytes if item.filename == "word/document.xml" else zin.read(item.filename))

    # Post-write sanity check
    with zipfile.ZipFile(args.out_docx, "r") as zchk:
        chk_root = ET.fromstring(zchk.read("word/document.xml"))
        chk_ps = chk_root.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")
        body_text = "\n".join(get_text(p) for p in chk_ps[start_idx:end_idx])
        em_cnt = body_text.count("—")
        en_cnt = body_text.count("–")
        fn_marks = sorted(set(re.findall(r"\[(\d+)\]", body_text)), key=int)
        print(f"WROTE: {args.out_docx}")
        print(f"  Total DOCX paragraphs : {len(chk_ps)}")
        print(f"  Body em/en dashes     : {em_cnt} / {en_cnt}")
        print(f"  Body footnote markers : {len(fn_marks)} ({fn_marks[0] if fn_marks else '-'}..{fn_marks[-1] if fn_marks else '-'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
