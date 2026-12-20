#!/usr/bin/env python3
"""Lightweight stdlib diagnostics for /sitaka-publish Gate 2 pre-flight checks.

Measures dual word + character counts (with spaces) per section, [^N] footnote
parity, prose em/en dashes, table count, reference recency & hygiene heuristics,
and potential double-blind leaks. Zero external dependencies.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

REF_HEADING_RE = re.compile(
    r"^##\s+(?:References|Bibliography|Daftar Pustaka)\b.*$", re.M | re.I
)
END_REF_RE = re.compile(
    r"^##\s+(?:Abbreviations|Singkatan|Appendix|Lampiran)\b.*$", re.M | re.I
)
ABS_EN_RE = re.compile(
    r"^##\s+Abstract\s*\n+(.*?)\n+(?=\*\*Keywords\b|##\s|\Z)", re.S | re.M | re.I
)
ABS_ID_RE = re.compile(
    r"^##\s+Abstrak\s*\n+(.*?)\n+(?=\*\*Kata Kunci\b|##\s|\Z)", re.S | re.M | re.I
)
KW_RE = re.compile(r"^\*\*(?:Keywords|Kata Kunci):\*\*\s*(.+)$", re.M | re.I)
FN_DEF_RE = re.compile(r"^\[\^(\d+)\]:\s*(.+)$", re.M)
FN_USE_RE = re.compile(r"\[\^(\d+)\](?!:)")
TABLE_SEP_RE = re.compile(r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$", re.M)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[\dX]\b")
BLIND_KW_RE = re.compile(
    r"\b(?:grant\s+(?:no|number|id)|hibah\s+no|nomor\s+hibah|ucapan terima kasih)\b",
    re.I,
)
SUSPICIOUS_VENUE_RE = re.compile(
    r"\*(?:DergiPark|ResearchGate|Academia\.edu|Scribd|Semantic Scholar|[^*]*Pengabdian Masyarakat[^*]*)\*",
    re.I,
)


def strip_md_light(text: str) -> str:
    return re.sub(r"[*#]", "", text)


def analyze(path: pathlib.Path) -> dict:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    title = lines[0].lstrip("# ").strip() if lines else ""

    m_abs_en = ABS_EN_RE.search(text)
    m_abs_id = ABS_ID_RE.search(text)
    abs_en = m_abs_en.group(1).strip() if m_abs_en else ""
    abs_id = m_abs_id.group(1).strip() if m_abs_id else ""

    kw_matches = KW_RE.findall(text)
    kw_counts = [
        len([k for k in re.split(r"[;,]", kw.rstrip(".")) if k.strip()])
        for kw in kw_matches
    ]

    # Split footnotes definitions out of body calculation
    fn_defs_list = FN_DEF_RE.findall(text)
    fn_defs = {k: v for k, v in fn_defs_list}
    text_no_defs = FN_DEF_RE.sub("", text)
    fn_inline = FN_USE_RE.findall(text_no_defs)
    inline_set = set(fn_inline)
    def_set = set(fn_defs.keys())

    # Split References section cleanly
    m_ref = REF_HEADING_RE.search(text_no_defs)
    if m_ref:
        before_refs = text_no_defs[: m_ref.start()]
        after_ref_hdr = text_no_defs[m_ref.end() :]
        m_end = END_REF_RE.search(after_ref_hdr)
        refs_raw = after_ref_hdr[: m_end.start()] if m_end else after_ref_hdr
    else:
        before_refs = text_no_defs
        refs_raw = ""

    refs = [r.strip() for r in re.split(r"\n\s*\n", refs_raw.strip()) if r.strip()]
    cur_year = dt.date.today().year
    ref_years = []
    suspicious_venues = []
    non_doi_urls = 0
    for r in refs:
        r_no_access = re.sub(r"\(accessed [^)]*\)", "", r, flags=re.I)
        if not re.search(r"\b(?:n\.d\.|t\.t\.)[a-z]?(?:\)|:)", r_no_access, re.I):
            ym = re.search(r"(?:\(| )((?:1[89]|20)\d{2})[a-z]?(?:\)|:)", r_no_access)
            if ym:
                ref_years.append(int(ym.group(1)))
        if SUSPICIOUS_VENUE_RE.search(r):
            suspicious_venues.append(r[:110] + ("..." if len(r) > 110 else ""))
        if ("http://" in r or "https://" in r) and "doi.org/" not in r:
            non_doi_urls += 1

    y5 = sum(1 for y in ref_years if y >= cur_year - 5)
    y10 = sum(1 for y in ref_years if y >= cur_year - 10)
    n_refs = len(refs)

    # Characters excluding abstract text(s)
    excl_abs = text
    if abs_en:
        excl_abs = excl_abs.replace(abs_en, "")
    if abs_id:
        excl_abs = excl_abs.replace(abs_id, "")

    # Dashes in body (before refs, excluding footnote defs)
    em_dashes = before_refs.count("—")
    # En dash not flanked by digits (filters numeric ranges like 12–15)
    prose_en_dashes = len(re.findall(r"(?<!\d)–(?!\d)", before_refs))

    # Blinding leak scan (exclude placeholder brackets [FILL: ...])
    scan_text = re.sub(r"\[(?:FILL|To be completed)[^\]]*\]", "", before_refs, flags=re.I)
    blinding_leaks = (
        EMAIL_RE.findall(scan_text)
        + ORCID_RE.findall(scan_text)
        + BLIND_KW_RE.findall(scan_text)
    )

    return {
        "file": path.name,
        "title": title,
        "title_words": len(title.split()),
        "title_chars": len(title),
        "abstract_en_words": len(abs_en.split()) if abs_en else 0,
        "abstract_en_chars": len(abs_en),
        "abstract_id_words": len(abs_id.split()) if abs_id else 0,
        "abstract_id_chars": len(abs_id),
        "keywords_counts": kw_counts,
        "body_words_excl_refs_defs": len(before_refs.split()),
        "body_chars_excl_refs_defs": len(before_refs),
        "footnotes_inline": len(fn_inline),
        "footnotes_unique": len(inline_set),
        "footnotes_defs": len(fn_defs),
        "footnotes_missing_defs": sorted(inline_set - def_set, key=int),
        "footnotes_unused_defs": sorted(def_set - inline_set, key=int),
        "footnotes_chars": sum(len(v) for v in fn_defs.values()),
        "references_count": n_refs,
        "references_chars": len(refs_raw.strip()),
        "ref_years_parsed": len(ref_years),
        "ref_last_5y": f"{y5}/{n_refs} ({(y5 / n_refs * 100):.1f}%)" if n_refs else "0/0",
        "ref_last_10y": f"{y10}/{n_refs} ({(y10 / n_refs * 100):.1f}%)" if n_refs else "0/0",
        "ref_non_doi_urls": non_doi_urls,
        "ref_heuristics_flags": suspicious_venues,
        "total_excl_abstract_chars_raw": len(excl_abs),
        "total_excl_abstract_chars_rendered": len(strip_md_light(excl_abs)),
        "tables_count": len(TABLE_SEP_RE.findall(before_refs)),
        "em_dash_count": em_dashes,
        "prose_en_dash_count": prose_en_dashes,
        "blinding_leaks": blinding_leaks,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Pre-flight diagnostics for /sitaka-publish")
    parser.add_argument("manuscript", type=pathlib.Path, help="Path to Markdown manuscript")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if not args.manuscript.is_file():
        print(f"ERROR: file not found: {args.manuscript}", file=sys.stderr)
        return 1

    stats = analyze(args.manuscript)
    if args.json:
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return 0

    print(f"=== /sitaka-publish Pre-Flight: {stats['file']} ===")
    print(f"Title             : {stats['title_words']}w / {stats['title_chars']} chars")
    if stats["abstract_en_chars"]:
        print(f"Abstract (EN)     : {stats['abstract_en_words']}w / {stats['abstract_en_chars']} chars (w/ spaces)")
    if stats["abstract_id_chars"]:
        print(f"Abstrak (ID)      : {stats['abstract_id_words']}w / {stats['abstract_id_chars']} chars (w/ spaces)")
    print(f"Keywords counts   : {stats['keywords_counts']}")
    print(f"Body (excl refs)  : {stats['body_words_excl_refs_defs']}w / {stats['body_chars_excl_refs_defs']} chars")
    print(f"Footnotes         : inline={stats['footnotes_inline']} unique={stats['footnotes_unique']} defs={stats['footnotes_defs']} chars={stats['footnotes_chars']} missing={stats['footnotes_missing_defs']} unused={stats['footnotes_unused_defs']}")
    print(f"References        : {stats['references_count']} ({stats['references_chars']} chars) | 5y={stats['ref_last_5y']} | 10y={stats['ref_last_10y']} | non-DOI URLs={stats['ref_non_doi_urls']}")
    print(f"Total excl abs    : raw={stats['total_excl_abstract_chars_raw']} | rendered={stats['total_excl_abstract_chars_rendered']} chars (w/ spaces)")
    print(f"Tables            : {stats['tables_count']}")
    print(f"Dashes (body)     : em_dash={stats['em_dash_count']} | prose_en_dash={stats['prose_en_dash_count']}")
    print(f"Blinding leaks    : {stats['blinding_leaks']}")
    if stats["ref_heuristics_flags"]:
        print("Ref heuristic flags:")
        for f in stats["ref_heuristics_flags"]:
            print(f"  - {f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
