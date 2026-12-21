---
name: sitaka-word
description: >-
  Mode H — Manuscript Compilation, Typesetting & Native Word Export (/sitaka-word).
  Replaces /sitaka-export. Compiles multi-chapter Markdown (0 orphan refs/notes),
  converts [^N] Markdown footnotes into native word/footnotes.xml, applies 10
  academic/book/Arabic-RTL presets with native Heading 1–3, Auto-BiDi/RTL,
  3-rule Open Tables, hanging-indent bibliographies, --blind metadata scrubbing,
  and enforces a strict post-export verification gate.
---

# /sitaka-word — Mode H: Compilation, Typesetting & Native Word Export

Unified standalone engine replacing `/sitaka-export`. Merges lossless manuscript export with the lean core of `word-heading-manager` (10 presets, native `Heading 1–3`, Auto-BiDi/RTL Arabic, Open Tables, `SEQ` captions, Roman/Arabic paging, `audit`, `extract`) plus native `word/footnotes.xml` rendering for existing Markdown `[^N]` markers.

## Scope & Zero-Overlap Handoffs
- **Broad literature discovery & synthesis** → `/sitaka-research`
- **Claim-level grounding & replacement citations** → `/sitaka-cite`
- **Single DOI/URL metadata & retraction check** → `/sitaka-doi`
- **CSL citation rendering (*Ibid.*, *Op. cit.*), `[@key]` & live Mendeley/Zotero** → `/mendeley-cite`
- **Journal targeting, blinding checklist & rebuttal** → `/sitaka-publish`
- **Prose polish & anti-AI-slop audit** → `/sitaka-polish`
- **Final `.md` compile, native `word/footnotes.xml`, layout/RTL presets & `.docx` gate** → **`/sitaka-word`**

> If a draft still contains unresolved `[@key]` markers or requires CSL *Ibid./Op. cit.* rules from Mendeley, run `/mendeley-cite` first to produce `[^N]` Markdown, then export with `/sitaka-word`.

## Quick Start (`uv run`)

All commands run via `uv run` (PEP 723 auto-loads `python-docx` and `lxml`; `<SKILL_DIR>` is this skill's directory).

```bash
# Default A4 1-column international journal (with author metadata)
uv run <SKILL_DIR>/scripts/sitaka_word.py quick manuscript.md --author "Author Name"

# Double-blind copy (omits author block & scrubs DOCX author metadata)
uv run <SKILL_DIR>/scripts/sitaka_word.py quick manuscript.md journal-intl --blind

# Compile multiple chapter .md files first (dedup A-Z bibliography + zero-orphan check)
uv run <SKILL_DIR>/scripts/sitaka_word.py compile ch1.md ch2.md -o manuscript_compiled.md

# Other presets (book, thesis, Arabic RTL) or polish an existing .docx
uv run <SKILL_DIR>/scripts/sitaka_word.py quick draft.md thesis-id
uv run <SKILL_DIR>/scripts/sitaka_word.py quick kitab.md book-arabic-rtl --book-title "عنوان الكتاب"
uv run <SKILL_DIR>/scripts/sitaka_word.py quick existing.docx paper-id
```

## Subcommands

| Command | Purpose |
| :--- | :--- |
| `quick <file.md\|docx> [preset]` | Smart one-command export/polish + strict gate + audit (default preset: `journal-intl`) |
| `compile <ch1.md> <ch2.md> -o <out.md>` | Merge chapters, unify `[^N]` notes, dedup/sort A–Z bibliography, verify `0` orphans |
| `md-to-docx <in.md> <out.docx>` | Convert Markdown → `.docx` with native `word/footnotes.xml`, `Heading 1–3`, BiDi/RTL |
| `apply-preset <in.docx> <out.docx>` | Restyle existing `.docx` (headings, margins, page numbers, tables, fake-heading promotion) |
| `audit <file.docx>` | Audit heading hierarchy, fake headings, Arabic/RTL, tables, captions, margins & paging |
| `extract <file.docx>` | Extract headings & numbering as `md`, `json`, or `tree` |
| `list-presets` | List all 10 bundled presets (`resources/presets.json`) |

## Bundled Presets (10)
- **Academic & Professional:** `journal-intl` *(default, A4 1-col)*, `thesis-id`, `paper-id`, `report-sop`
- **Book & Multilingual:** `book-textbook-unesco`, `book-nonfiction-a5`, `book-novel`, `book-history-pocket`, `book-arabic-rtl`, `book-en-academic`

Key overrides (across `quick`, `md-to-docx`, `apply-preset`): `--author`, `--affiliation`, `--email`, `--blind`, `--font`, `--font-size`, `--arabic-font`, `--arabic-size`, `--line-spacing`, `--space-before`, `--space-after`, `--first-line-indent`, `--hanging-indent`, `--align`, `--lang`, `--rtl`, `--margins TOP,LEFT,BOTTOM,RIGHT`, `--paper`, `--no-page-break`, `--no-auto-number`.

## Built-In OOXML Invariants
1. **Native Footnotes (`word/footnotes.xml`):** Converts `[^N]` inline and `[^N]: ...` definitions into clickable superscript `<w:footnoteReference>` elements with Markdown formatting and Auto-BiDi Arabic.
2. **Native Headings (`Heading 1–3`):** Real Word styles for Navigation Pane & TOC (never manual bold `'Normal'`).
3. **Auto-BiDi / RTL Arabic:** Splits mixed scripts cleanly and sets `w:bidi`, `w:rtl`, `w:cs` Arabic font, and `ar-SA` proofing tag.
4. **Prefix-Match Hanging-Indent Bibliography:** Any `Daftar Pustaka`, `References`, or `Bibliography` heading (even with suffixes like `(Chicago Notes & Bibliography Style)`) automatically receives `1.0 cm` hanging indent.
5. **3-Rule Academic Open Table:** Removes vertical/inner borders, sets `w:tblHeader` + `w:cantSplit`.

## Strict Verification Gate (Must PASS)
Runs automatically on `md-to-docx` and `quick` (exits non-zero on failure):
- `MD content words == DOCX body words + footnote text words` (lossless)
- `MD tables == DOCX tables`
- `Raw markers == 0` (`**`, `##`, literal `[^N]`, stray `_text_`)
- `word/footnotes.xml` count == `<w:footnoteReference>` count == MD footnote definitions
- `skipped_levels == 0`, `empty_headings == 0`, `fake_headings == 0`
- Arabic paragraphs carry `w:bidi` / `w:rtl`
- All bibliography entries carry hanging indent

After opening in Microsoft Word, remind the user to press **`Ctrl + A`** then **`F9`** to refresh TOC/LOT/LOF and `SEQ` field numbers if present.
