---
name: sitaka-export
description: >-
  Mode H — Manuscript Compilation & Lossless DOCX Export (/sitaka-export).
  Compile multi-chapter Markdown drafts into one unified manuscript with
  deduplicated APA 7th references (0 orphan entries) and export losslessly to
  1-column A4 academic journal Word (.docx) format.
---

# /sitaka-export — Mode H: Manuscript Compilation & Lossless DOCX Export

Compile multi-section Markdown drafts into a single publication-ready manuscript and convert losslessly to **1-column A4 `.docx`** without omitted words, broken inline formatting, or leaky metadata.

## 1. Unified Markdown Compilation (`.md`)

Before converting to Word when a manuscript spans multiple chapter files:
1. **Concatenate in Order:** Merge chapter Markdown files sequentially, prepend journal front matter (`# Title`, optional `**English Title:**`, `## Abstract` / `## Abstrak`, `**Keywords:**` / `**Kata Kunci:**`), and strip per-chapter reference lists.
2. **Merge & Deduplicate Bibliography:** Consolidate all reference entries into one final `## References` or `## Daftar Pustaka` block, deduplicate exact/DOI duplicates, and sort alphabetically (A–Z, APA 7th).
3. **Zero-Orphan Check:** Programmatically verify `0` orphan entries (every reference in the bibliography is cited in the body, and every inline citation — excluding standard sacred-text citations — resolves in the bibliography).

## 2. Lossless `.md` -> `.docx` Export (1-Column A4)

Run the bundled script [scripts/sitaka_docx_export.py](./scripts/sitaka_docx_export.py) (requires optional `python-docx`, via `pip install -e ".[export]"` or `uv run --with python-docx`):

```bash
# Standard submission copy (with author block)
uv run --with python-docx python skills/sitaka-export/scripts/sitaka_docx_export.py \
  manuscript.md --output manuscript.docx \
  --author "Author Name" --affiliation "Department, University" --email "author@example.edu"

# Double-blind manuscript copy (omits author block & scrubs DOCX author metadata)
uv run --with python-docx python skills/sitaka-export/scripts/sitaka_docx_export.py \
  manuscript.md --output manuscript_blinded.docx
```

### Enforced Academic XML Invariants
1. **Uniform Font Family:** Applies `Times New Roman` across `w:ascii`, `w:hAnsi`, `w:eastAsia`, and `w:cs` on every run so Word never falls back to default fonts.
2. **Stateful Inline Parser:** Uses a toggle-state scanner for `***`, `**`, and `*` so nested formatting inside tables or abstracts never leaves raw `*` artifacts.
3. **Academic Open Table (16 cm):** Removes all vertical and inner horizontal borders (`val="none"`), renders only 3 horizontal rules (`1 pt` header top, `0.75 pt` header bottom, `1 pt` table bottom), and enables `w:tblHeader` + `w:cantSplit`.
4. **Automatic Page Numbering:** Sets `different_first_page_header_footer = True` and inserts a right-aligned `PAGE` XML field (`9 pt`) starting on page 2.
5. **Hanging-Indent Bibliography:** Automatically applies `1.0 cm` hanging indent to `## References`, `## Daftar Pustaka`, or `## Bibliography`.

## 3. Mandatory Verification Gate

By default, `sitaka_docx_export.py` runs an automated verification check immediately after saving and exits non-zero on failure:
- `MD content words == DOCX body words` (zero omitted text).
- `MD table count == DOCX table count`.
- `Raw ** or ## markers remaining == 0`.

## 4. Handoffs (Zero Overlap)

- Substantive drafting or bibliography creation → `/sitaka-write` or `/sitaka-cite`
- Prose polish & anti-AI-slop audit → `/sitaka-polish`
- Blinding checklist, cover letter & journal submission package → `/sitaka-publish`
