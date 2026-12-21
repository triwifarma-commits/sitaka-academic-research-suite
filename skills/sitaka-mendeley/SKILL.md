---
name: sitaka-mendeley
description: >-
  Mode K — Mendeley Library & CSL Citations (/sitaka-mendeley) for managing a personal Mendeley library through
  mendeley-mcp and rendering CSL citations from [@key] markers. Reads .bib, .ris, or
  CSL-JSON (Mendeley/Zotero exports), produces footnotes with Ibid./Op. cit./Loc. cit.
  or in-text citations plus a bibliography, and can write live Mendeley Desktop
  (Cite-O-Matic) fields with --word-field csl.
---

# /sitaka-mendeley — Mode K: Mendeley Library & CSL Citation Rendering

Mode K turns `[@key]` markers into verified footnotes, in-text citations, and a bibliography, using sources that already exist in the user's library.

**Boundary:** this skill alone owns the Mendeley library, CSL styles, `_Footnoted.md` (`[^N]`), and `--word-field csl` (Cite-O-Matic). `/sitaka-word` alone owns everything after `[^N]`: chapter compilation, layout presets, RTL, tables, captions, and the lossless gate. The `.docx` written here is a plain working copy, not a final layout.

## 1. Zero-Hallucination Rules
1. Every citation must resolve to a real entry. Source priority: **(1)** `mendeley-mcp` → **(2)** a local `.bib` / `.ris` / CSL-JSON file → **(3)** `sitaka-mcp` (`verify_doi`, `format_citations` with `bibtex` or `ris`).
2. Never invent a DOI, page number, year, publisher, or Mendeley UUID. Unresolved keys stay visible as `[MISSING_REF: key]`.
3. Always run with `--strict` before handing a file over, and report the gate result.

## 2. Marker Syntax
- `[@smith2024]` · `[@smith2024, p. 12]` · `[@smith2024, hlm. 45-48]` · `[@smith2024, p. 12; @jones2022]`
- Keep one `_CiteKey.md` draft. The engine moves the marker after the period for note styles and before it for in-text styles. Markers inside code blocks are left alone.

## 3. Modes

| Mode | Input | Output |
|---|---|---|
| `hybrid` *(default)* | `.md` + refs | `<out>_resolved.md` and a simple `.docx` |
| `md-only` | `.md` + refs | `.md` with `[^N]` notes (note styles) or in-text citations, plus bibliography |
| `docx-only` | `.docx` + refs | New `*_cited.docx`; the input is never changed |

`docx-only` rebuilds each cited paragraph as plain text (the report warns when formatting was present), does not process table cells, and refuses note styles if the document already has footnotes. Prefer Markdown input.

## 4. Commands (`uv run`)
`<SKILL_DIR>` is this skill's directory. PEP 723 headers load all dependencies.

```bash
# Footnoted Markdown for /sitaka-word (Indonesian Chicago notes)
uv run <SKILL_DIR>/scripts/csl_cite.py --input draft_CiteKey.md --refs library.bib \
  --style chicago-note-id.csl --mode md-only --out draft_Footnoted.md --strict

# Live fields for Mendeley Desktop (Cite-O-Matic); start from an in-text style
uv run <SKILL_DIR>/scripts/csl_cite.py --input draft_CiteKey.md --refs library.bib \
  --style apa-7th.csl --word-field csl --out draft_mendeley.docx --strict

# Save the user's Mendeley ID once, from any .docx with a Cite-O-Matic citation
uv run <SKILL_DIR>/scripts/extract_mendeley_uid.py sample.docx --save
```

`--word-field none` is the default and writes native Word footnotes or plain text. Use `csl` only when the user wants to keep editing citations in Mendeley Desktop: see [references/word_citeomatic_guide.md](references/word_citeomatic_guide.md). The modern *Mendeley Cite* add-in is not supported.

## 5. Bundled Styles (`resources/csl/`)

| Style | Class | Use |
|---|---|---|
| `chicago-note-id.csl` *(default)* | note | Chicago notes in Indonesian (*Ibid.*, *hlm.*, *dkk.*) |
| `chicago-note-en.csl`, `turabian-note-en.csl` | note | English Chicago / Turabian notes |
| `campus-id-classic.csl` | note | Indonesian campus style (*Ibid.*, *Op. cit.*, *Loc. cit.*) |
| `apa-7th.csl`, `mla-9th.csl` | in-text | Author-date / author-page |
| `ieee.csl`, `iso-690-numeric-safe.csl` | in-text | Numeric `[1]` |

These are compact approximations. When a journal requires the exact official style, download its CSL file and pass the path to `--style` ([notes](resources/csl/apa-7th-note.md)).

## 6. Mendeley Library (`mendeley-mcp`)
- **Read freely:** search the library, list folders, read PDFs and annotations, and export `.bib` with `mendeley_export_bibtex`.
- **Write only after both steps:** (1) check for duplicates with `mendeley_get_by_doi` or `mendeley_search_library`; (2) show the exact change and wait for the user's confirmation. This covers adding, updating, noting, and moving documents, and every folder change.
- **Deleting is permanent.** Confirm each `mendeley_delete_document` or `mendeley_delete_folder` separately, naming the item.
- Tool map, login, and troubleshooting: [references/mendeley_mcp_guide.md](references/mendeley_mcp_guide.md). Without the MCP server, ask for an exported `.bib` or `.ris`.

## 7. Verification Gate
The JSON report must show an empty `missing_refs`, `unparsed_markers: 0`, `unique_cited_keys == bibliography_entries`, and `docx_check: ok` when a `.docx` was written.
Exit codes: `0` pass · `1` bad input · `2` DOCX integrity failure · `3` `--strict` failure.

## 8. Scope Boundaries & Handoffs (Zero Overlap)
- **Finding new literature** → `/sitaka-research`; **choosing sources for a claim** → `/sitaka-cite`; **one DOI** → `/sitaka-doi`
- **Checking that sources support the claims** → `/sitaka-audit`
- **Chapter compilation, 10 layout presets, RTL Arabic, tables, captions, lossless gate** → `/sitaka-word`, using the `_Footnoted.md` output
- Edit `_CiteKey.md` and re-run to change style. Do not re-run the engine on `_Footnoted.md`, and do not expect Word edits to flow back to Markdown.
