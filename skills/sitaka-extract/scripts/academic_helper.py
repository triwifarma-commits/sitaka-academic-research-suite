#!/usr/bin/env python3
"""Lean stdlib-only helper for /sitaka-extract academic workflows.

Subcommands:
  check <downloads_dir>              Check manifest health and detect full_text vs preview vs scanned.
  clean <paper_or_downloads_dir>     Convert processed/main.txt into clean, reflowed artikel_bersih.md.
  find  <dir> <query> [--max N]      Search verbatim quotes across wrapped lines with page numbers.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

_PREVIEW_PATTERNS = (
    re.compile(r"bookpreview[-_]?pdf", re.I),
    re.compile(r"preview\s+(only|edition|copy)", re.I),
    re.compile(r"this page intentionally left blank", re.I),
    re.compile(r"downloaded from\s+http://direct\.mit\.edu/.+bookpreview", re.I),
)

_WATERMARK_LINE_PATTERNS = (
    re.compile(r"^Downloaded from\s+https?://\S+.*$", re.I),
    re.compile(r"^This page intentionally left blank\s*$", re.I),
    re.compile(r"^See the Terms and Conditions\s*\(https?://.+\).*$", re.I),
    re.compile(r"^\d+,\s*\d{4},\s*\d+,\s*Downloaded from\s+https?://.*$", re.I),
    re.compile(r"^.*\.indb\s+\d+\s+\d{1,2}/\d{1,2}/\d{2,4}\s+\d{1,2}:\d{2}\s*[AP]M\s*$", re.I),
)

_INVISIBLE_ARTIFACTS_RE = re.compile(r"[\u00ad\ufffe\uffff\u200b\u200c\u200d\ufeff]")
_SPACE_ARTIFACTS_RE = re.compile(r"[\u2003\u2002\u00a0\u2009]+")
_PAGE_START_RE = re.compile(r"^---\s*PAGE\s+(\d+)\s+START\s*---\s*$")
_PAGE_END_RE = re.compile(r"^---\s*PAGE\s+(\d+)\s+END\s*---\s*$")
_PAGE_COMMENT_RE = re.compile(r"^<!--\s*hlm\s+(\d+)\s*-->$")
_IMAGE_TAG_RE = re.compile(r"<IMAGE_\d+\b[^>]*>")
_TABLE_OPEN_RE = re.compile(r"<TABLE\b[^>]*>")
_TABLE_CLOSE_RE = re.compile(r"</TABLE>")
_LIST_START_RE = re.compile(r"^(?:[-*•▪◦]|\d+[.)]|\(\d+\)|[a-zA-Z][.)])\s+")
_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*\s*[\|.:\-]\s*\S.*|Abstract|Introduction|Conclusion|References|Bibliography|Acknowledgements?)$", re.I)
_SENTENCE_END_CHARS = (".", "?", "!", ":", "\"", "”", "’")


def _sanitize_pdf_chars(text: str) -> str:
  """Removes invisible PDF soft-hyphen/noncharacter artifacts and normalizes wide spaces."""
  text = _INVISIBLE_ARTIFACTS_RE.sub("", text)
  text = _SPACE_ARTIFACTS_RE.sub(" ", text)
  return text


def _iter_paper_dirs(target: pathlib.Path) -> list[pathlib.Path]:
  """Returns paper directories containing processed/paper_manifest.json or processed/main.txt."""
  if (target / "processed" / "main.txt").is_file() or (
      target / "processed" / "paper_manifest.json"
  ).is_file():
    return [target]
  if target.name == "processed" and (
      (target / "main.txt").is_file() or (target / "paper_manifest.json").is_file()
  ):
    return [target.parent]
  found: list[pathlib.Path] = []
  if target.is_dir():
    for child in sorted(target.iterdir()):
      if child.is_dir() and (
          (child / "processed" / "main.txt").is_file()
          or (child / "processed" / "paper_manifest.json").is_file()
      ):
        found.append(child)
  return found


def _load_paper_meta(pdir: pathlib.Path) -> dict[str, object]:
  meta: dict[str, object] = {"title": pdir.name, "doi": None, "pages": 0}
  logs_path = pdir / "logs.json"
  if logs_path.is_file():
    try:
      data = json.loads(logs_path.read_text(encoding="utf-8"))
      if isinstance(data, list) and data:
        data = data[0]
      if isinstance(data, dict):
        if data.get("title"):
          meta["title"] = str(data["title"])
        if data.get("doi"):
          meta["doi"] = str(data["doi"])
    except (json.JSONDecodeError, OSError):
      pass
  manifest_path = pdir / "processed" / "paper_manifest.json"
  if manifest_path.is_file():
    try:
      manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
      pdfs = manifest.get("pdfs", [])
      if pdfs and isinstance(pdfs[0], dict):
        meta["pages"] = int(pdfs[0].get("num_pages") or 0)
        meta["tables"] = len(pdfs[0].get("tables") or [])
        meta["figures"] = len(pdfs[0].get("figures") or [])
        meta["error"] = pdfs[0].get("error")
    except (json.JSONDecodeError, OSError):
      pass
  return meta


def _classify_completeness(text: str, num_pages: int, has_tables: int, text_bytes: int) -> tuple[str, str]:
  """Heuristic classification: full_text vs preview_suspected vs scanned_or_ocr_needed."""
  if num_pages >= 1 and (text_bytes / max(num_pages, 1)) < 250:
    return "scanned_or_ocr_needed", "minimal_extractable_text"

  reasons: list[str] = []
  for pat in _PREVIEW_PATTERNS:
    if pat.search(text):
      reasons.append(f"marker:{pat.pattern[:28]}")
      break

  lower_tail = text[-6000:].lower()
  has_end_section = any(
      kw in lower_tail for kw in ("references", "bibliography", "acknowledg", "conclusion", "index")
  )
  first_2k = text[:2000].lower()
  looks_like_book = any(
      kw in first_2k for kw in ("contents", "table of contents", "interventions: education", "library of congress")
  )
  if looks_like_book and num_pages < 120:
    reasons.append(f"book_excerpt({num_pages}p)")
  if num_pages <= 25 and not has_end_section and text_bytes < 55000:
    reasons.append("short_no_end_section")
  if num_pages >= 1 and (text_bytes / max(num_pages, 1)) < 1800 and has_tables == 0:
    reasons.append("sparse_text_per_page")

  if reasons:
    return "preview_suspected", "; ".join(reasons)
  return "full_text", "ok"


def cmd_check(args: argparse.Namespace) -> int:
  target = pathlib.Path(args.dir)
  paper_dirs = _iter_paper_dirs(target)
  if not paper_dirs:
    print(f"No processed paper directories found under: {target}", file=sys.stderr)
    return 1

  rows: list[tuple[str, int, int, int, int, str, str]] = []
  for pdir in paper_dirs:
    proc = pdir / "processed"
    mpath = proc / "paper_manifest.json"
    tpath = proc / "main.txt"
    if not mpath.is_file():
      rows.append((pdir.name, 0, 0, 0, 0, "missing_manifest", "no paper_manifest.json"))
      continue
    meta = _load_paper_meta(pdir)
    if meta.get("error"):
      rows.append((pdir.name, 0, 0, 0, 0, "error", str(meta["error"])))
      continue
    num_pages = int(meta.get("pages") or 0)
    n_tables = int(meta.get("tables") or 0)
    n_figs = int(meta.get("figures") or 0)
    raw_text = tpath.read_text(encoding="utf-8", errors="replace") if tpath.is_file() else ""
    clean_raw = _sanitize_pdf_chars(raw_text)
    text_bytes = len(clean_raw.encode("utf-8"))
    status, note = _classify_completeness(clean_raw, num_pages, n_tables, text_bytes)
    rows.append((pdir.name, num_pages, n_tables, n_figs, text_bytes, status, note))

  print("| Folder DOI | Hlm | Tabel | Gambar | Byte Teks | Status | Catatan |")
  print("| :--- | ---: | ---: | ---: | ---: | :--- | :--- |")
  for name, pages, tables, figs, bsize, status, note in rows:
    print(f"| `{name}` | {pages} | {tables} | {figs} | {bsize} | `{status}` | {note} |")

  full_cnt = sum(1 for r in rows if r[5] == "full_text")
  prev_cnt = sum(1 for r in rows if r[5] == "preview_suspected")
  scan_cnt = sum(1 for r in rows if r[5] == "scanned_or_ocr_needed")
  err_cnt = sum(1 for r in rows if r[5] in ("error", "missing_manifest"))
  print(
      f"\nSUMMARY: total={len(rows)} full_text={full_cnt}"
      f" preview_suspected={prev_cnt} scanned_or_ocr_needed={scan_cnt} error={err_cnt}"
  )
  return 0


def _is_heading_line(s: str) -> bool:
  if not s or len(s) > 100:
    return False
  if _HEADING_RE.match(s):
    return True
  letters = [c for c in s if c.isalpha()]
  if len(letters) >= 4 and sum(1 for c in letters if c.isupper()) / len(letters) > 0.85:
    return True
  return False


def _reflow_paragraph_lines(lines: list[str]) -> list[str]:
  """Reflows soft-wrapped PDF lines into readable paragraphs."""
  if not lines:
    return []
  lengths = sorted(len(x) for x in lines if len(x) > 20)
  wrap_width = lengths[int(len(lengths) * 0.8)] if lengths else 80
  short_thresh = max(35, int(wrap_width * 0.68))

  paragraphs: list[str] = []
  buf: list[str] = []

  def flush() -> None:
    if not buf:
      return
    merged = buf[0]
    for nxt in buf[1:]:
      if merged.endswith("-") and nxt and nxt[0].islower() and len(merged) >= 2 and merged[-2].isalpha():
        merged = merged[:-1] + nxt
      else:
        merged = merged + " " + nxt
    merged = re.sub(r"[ \t]{2,}", " ", merged).strip()
    if merged:
      paragraphs.append(merged)
    buf.clear()

  for raw in lines:
    s = re.sub(r"[ \t]{2,}", " ", raw).strip()
    if not s:
      # Single blank lines come from pdfplumber line spacing; break only on
      # headings, lists, or short sentence-ending lines.
      continue
    if _is_heading_line(s):
      flush()
      paragraphs.append(s)
      continue
    if _LIST_START_RE.match(s):
      flush()
      buf.append(s)
      continue
    if buf:
      prev = buf[-1]
      if prev.endswith(_SENTENCE_END_CHARS) and len(prev) < short_thresh:
        flush()
      elif _is_heading_line(prev):
        flush()
    buf.append(s)

  flush()
  return paragraphs


def _yaml_escape(val: str) -> str:
  return val.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").strip()


def _clean_text(raw: str, meta: dict[str, object], completeness: str) -> str:
  raw = _sanitize_pdf_chars(raw.replace("\r\n", "\n").replace("\r", "\n").replace("\x0c", "\n"))
  title = str(meta.get("title") or "Untitled")
  doi = meta.get("doi")
  pages = int(meta.get("pages") or 0)

  header = ["---", f'title: "{_yaml_escape(title)}"']
  if doi:
    header.append(f'doi: "{_yaml_escape(str(doi))}"')
  header.append(f"pages: {pages}")
  header.append(f'completeness: "{completeness}"')
  header.extend(["---", "", f"# {title}", ""])

  out_blocks: list[str] = ["\n".join(header)]
  prose_buf: list[str] = []
  in_table = False
  table_buf: list[str] = []

  def flush_prose() -> None:
    if prose_buf:
      paras = _reflow_paragraph_lines(prose_buf)
      if paras:
        out_blocks.append("\n\n".join(paras))
      prose_buf.clear()

  for line in raw.split("\n"):
    stripped = line.strip()
    m_start = _PAGE_START_RE.match(stripped)
    if m_start:
      flush_prose()
      out_blocks.append(f"<!-- hlm {m_start.group(1)} -->")
      continue
    if _PAGE_END_RE.match(stripped):
      flush_prose()
      continue
    if _TABLE_OPEN_RE.search(stripped):
      flush_prose()
      in_table = True
      table_buf = []
      continue
    if _TABLE_CLOSE_RE.search(stripped):
      in_table = False
      if table_buf:
        out_blocks.append("```text\n" + "\n".join(table_buf).rstrip() + "\n```")
        table_buf = []
      continue
    if in_table:
      table_buf.append(line.rstrip())
      continue
    cleaned = _IMAGE_TAG_RE.sub("", line).strip()
    if any(p.match(cleaned) for p in _WATERMARK_LINE_PATTERNS):
      continue
    prose_buf.append(cleaned)

  flush_prose()
  final = "\n\n".join(b.strip() for b in out_blocks if b.strip()) + "\n"
  return final


def cmd_clean(args: argparse.Namespace) -> int:
  target = pathlib.Path(args.dir)
  paper_dirs = _iter_paper_dirs(target)
  if not paper_dirs:
    print(f"No processed paper directories found under: {target}", file=sys.stderr)
    return 1

  written = 0
  for pdir in paper_dirs:
    src = pdir / "processed" / "main.txt"
    if not src.is_file():
      continue
    meta = _load_paper_meta(pdir)
    raw = src.read_text(encoding="utf-8", errors="replace")
    clean_raw = _sanitize_pdf_chars(raw)
    status, _ = _classify_completeness(
        clean_raw,
        int(meta.get("pages") or 0),
        int(meta.get("tables") or 0),
        len(clean_raw.encode("utf-8")),
    )
    cleaned = _clean_text(raw, meta, status)
    out_path = pdir / "processed" / "artikel_bersih.md"
    out_path.write_text(cleaned, encoding="utf-8")
    n_lines = cleaned.count("\n")
    print(f"WROTE {out_path} ({len(cleaned.encode('utf-8'))} bytes, {n_lines} lines, {status})")
    written += 1

  print(f"CLEANED={written}")
  return 0


def _iter_searchable_paragraphs(src: pathlib.Path):
  """Yields (page_num, normalized_paragraph_text) for cross-line verbatim search."""
  cur_page = "?"
  buf: list[str] = []
  text = _sanitize_pdf_chars(src.read_text(encoding="utf-8", errors="replace"))
  in_yaml = text.startswith("---\n")
  yaml_done = not in_yaml

  def flush():
    if buf:
      para = " ".join(buf)
      para = re.sub(r"\s{2,}", " ", para).strip()
      buf.clear()
      if para:
        return para
    return None

  for line in text.split("\n"):
    s = line.strip()
    if not yaml_done:
      if s == "---" and in_yaml:
        in_yaml = False
        continue
      if s == "---" and not in_yaml:
        yaml_done = True
        continue
      continue
    mc = _PAGE_COMMENT_RE.match(s)
    if mc:
      p = flush()
      if p and cur_page != "?":
        yield cur_page, p
      cur_page = mc.group(1)
      continue
    ms = _PAGE_START_RE.match(s)
    if ms:
      p = flush()
      if p and cur_page != "?":
        yield cur_page, p
      cur_page = ms.group(1)
      continue
    if _PAGE_END_RE.match(s) or s == "---":
      p = flush()
      if p and cur_page != "?":
        yield cur_page, p
      continue
    if not s:
      p = flush()
      if p and cur_page != "?":
        yield cur_page, p
      continue
    if buf and buf[-1].endswith("-") and s[0].islower():
      buf[-1] = buf[-1][:-1] + s
    else:
      buf.append(s)

  p = flush()
  if p and cur_page != "?":
    yield cur_page, p


def cmd_find(args: argparse.Namespace) -> int:
  target = pathlib.Path(args.dir)
  paper_dirs = _iter_paper_dirs(target)
  if not paper_dirs:
    print(f"No processed paper directories found under: {target}", file=sys.stderr)
    return 1

  flags = 0 if args.case_sensitive else re.I
  try:
    pattern = re.compile(args.query, flags)
  except re.error:
    pattern = re.compile(re.escape(args.query), flags)

  hits = 0
  radius = max(40, args.context)
  for pdir in paper_dirs:
    clean_file = pdir / "processed" / "artikel_bersih.md"
    raw_file = pdir / "processed" / "main.txt"
    src = clean_file if clean_file.is_file() else raw_file
    if not src.is_file():
      continue
    for page, para in _iter_searchable_paragraphs(src):
      for m in pattern.finditer(para):
        start = max(0, m.start() - radius)
        end = min(len(para), m.end() + radius)
        snippet = para[start:end].strip()
        if start > 0:
          snippet = "..." + snippet
        if end < len(para):
          snippet = snippet + "..."
        print(f'- `{pdir.name}` (hlm {page}): "{snippet}"  [{src.name}]')
        hits += 1
        if hits >= args.max:
          print(f"\n(Stopped at --max {args.max}; refine query for more specific quotes.)")
          return 0

  print(f"\nTOTAL_HITS={hits}")
  return 0


def main(argv: list[str] | None = None) -> int:
  if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
  if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

  parser = argparse.ArgumentParser(description="Lean academic helper for /sitaka-extract.")
  sub = parser.add_subparsers(dest="command", required=True)

  p_check = sub.add_parser("check", help="Check manifest health and detect full_text vs preview vs scanned.")
  p_check.add_argument("dir", help="Downloads root or single paper directory.")
  p_check.set_defaults(func=cmd_check)

  p_clean = sub.add_parser("clean", help="Convert processed/main.txt to clean, reflowed artikel_bersih.md.")
  p_clean.add_argument("dir", help="Downloads root or single paper directory.")
  p_clean.set_defaults(func=cmd_clean)

  p_find = sub.add_parser("find", help="Search verbatim quotes across wrapped lines with page numbers.")
  p_find.add_argument("dir", help="Downloads root or single paper directory.")
  p_find.add_argument("query", help="Keyword or regex to search.")
  p_find.add_argument("--max", type=int, default=12, help="Maximum hits to print (default: 12).")
  p_find.add_argument("--context", type=int, default=100, help="Characters of context around each match (default: 100).")
  p_find.add_argument("--case-sensitive", action="store_true", help="Enable case-sensitive search.")
  p_find.set_defaults(func=cmd_find)

  args = parser.parse_args(argv)
  return int(args.func(args))


if __name__ == "__main__":
  raise SystemExit(main())
