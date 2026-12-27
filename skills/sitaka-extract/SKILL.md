---
name: sitaka-extract
description: >-
  Mode J — Full-Text Acquisition, PDF Decomposition & Dataset Curation
  (/sitaka-extract). Download academic papers and supplements (PDF, XML, TeX,
  figures), decompose PDFs and supplementary files (.xlsx, .csv, .docx, .pptx, .epub, .html, .zip)
  into structured text/tables/bounding-box provenance, and curate verified
  structured datasets (JSON/CSV/Excel) from multi-paper collections.
---

# /sitaka-extract — Mode J: Full-Text Acquisition, Decomposition & Dataset Curation

Unified Sitaka pipeline for turning paper identifiers or local PDFs into **downloaded full texts**, **structured text/table/figure manifests**, and **provenance-verified scientific datasets**. You may enter at any phase depending on the user's input.

## 1. Zero-Hallucination Extraction Guardrails

- Every extracted measurement, value, or annotation MUST carry a verbatim source evidence quote and verifiable provenance (page/section, table/cell coordinate, or bounding box via `verify_provenance.py`).
- Never guess missing values, units, or sample sizes; mark absent fields `null` or `not_reported`.
- **Prerequisite Gate (`/sitaka-research` First):** Do not use this mode for broad literature search or topic discovery. If the user supplies a topic without DOIs, arXiv IDs, PMIDs, PMCIDs, or local PDFs, **auto-run `/sitaka-research` (Mode A) first** to produce verified DOIs/IDs, then pass them into `get_papers.py`.
- **Bibliography Folder Shortcut:** If the user passes a folder containing `daftar-pustaka.md` (or `.md`/`.docx` without PDFs), extract verified DOIs first, confirm scope, then pass the JSON file via `--input_json_path` (`-p`) — never `--input_json` (which expects an inline JSON string).
- Require `uv` on PATH (`uv --version`) to run bundled scripts; configure `OPENALEX_API_KEY` optionally for higher OpenAlex full-text download reliability.

## 2. Three-Phase Extraction Pipeline

Load the phase-specific reference guide before running scripts so exact CLI flags and schemas are followed (`<SKILL_DIR>` is the directory containing this `SKILL.md`):

1. **Phase 1 — Full-Text & Supplement Download** ([references/download_guide.md](./references/download_guide.md)):
   - Download PDFs, XMLs, LaTeX sources, figures, and supplements from arXiv, OpenAlex, PMC, and publishers:
     ```bash
     uv run <SKILL_DIR>/scripts/get_papers.py --input_json_path targets.json --download_dir <dir>
     ```
   - Supports DOIs, arXiv IDs, PMCIDs, PMIDs, and OpenAlex IDs (backed by `arxiv.py`, `openalex.py`, `pmc.py`, `publisher.py`, `paper.py`, `common.py`). Route OA full-text acquisition by domain modifier from `/sitaka-research`: prioritize `pmc`/`europe_pmc` for `D09`–`D11`, `arxiv` for `D13`–`D14`, and `shamela-mcp` for `M02`.
2. **Phase 2 — PDF & Supplement Decomposition** ([references/processing_guide.md](./references/processing_guide.md)):
   - Decompose a downloaded paper folder or individual PDF / supplement (`.xlsx`, `.xls`, `.csv`, `.tsv`, `.docx`, `.doc`, `.pptx`, `.epub`, `.html`, `.zip`) into text segments, layout-preserved tables, cropped figure PNGs, and `paper_manifest.json` with normalized `[0, 1]` bounding boxes:
     ```bash
     uv run <SKILL_DIR>/scripts/process_paper.py --paper_dir <dir>
     ```
   - Check `skipped` in `paper_manifest.json` and tell the user which files were not read and why. `.epub` and `.html` have no page numbers: never cite the `page_number: 1` that the verifier reports for them.
   - **Completeness & Clean-Copy Step (Mandatory after Phase 2):**
     ```bash
     python <SKILL_DIR>/scripts/academic_helper.py check <downloads_dir>
     python <SKILL_DIR>/scripts/academic_helper.py clean <downloads_dir>
     ```
     Flag `preview_suspected` files (e.g., `bookpreview-pdf`, short book excerpts) and `scanned_or_ocr_needed` PDFs before citing or extracting claims.
3. **Phase 3 — Structured Dataset Curation & Provenance Verification** ([references/curation_schema_guide.md](./references/curation_schema_guide.md)):
   - Define a strict extraction schema, extract records across single or multi-paper collections (using subagent delegation for large batches), and run programmatic provenance verification:
     ```bash
     uv run <SKILL_DIR>/scripts/verify_provenance.py --help
     ```
   - For quick verbatim quote lookup (cross-line aware) without full curation:
     ```bash
     python <SKILL_DIR>/scripts/academic_helper.py find <downloads_dir> "<kata kunci/regex>"
     ```
   - Export verified outputs as `.json`, `.csv`, or `.xlsx`.

## 3. Deliverable & Optional Sidecar Viewer

- **Lean On-Demand Outputs (Avoid Bloat):**
  - **Default (salin/baca artikel):** Deliver **`artikel_bersih.md`** per paper (and hand off to `/sitaka-word` if the user asks for `.docx`).
  - **Quote / Matrix Request:** Add **`matriks_kutipan.md`** (verbatim quote + page + citation + `full_text`/`preview` label).
  - **Heavy Dataset (JSON/CSV/XLSX + `verify_provenance.py`):** Run **only when requested** (e.g., structured/quantitative extraction or `dataset_viewer`).
- **Optional Interactive UI:** If the `scientific-literature` plugin's `dataset_viewer` MCP server is available, follow `curated_dataset_viewer` (`open_run` / `update_run`) to display the interactive filterable table. Never fail or block if the sidecar is unavailable.

## 4. Scope Boundaries & Handoffs (Zero Overlap)

- Broad paper discovery & screening → `/sitaka-research` (Mode A)
- Bulk bibliography audit & claim fact-checking → `/sitaka-audit` (Mode I)
- Drafting IMRaD manuscripts or comparative tables from curated datasets → `/sitaka-write` (Mode E; skips Pre-Write B2 PDF download)
- Prose polish & anti-AI-slop audit → `/sitaka-polish` (Mode F)
- Final `.md` compilation & lossless 1-column A4 `.docx` export → `/sitaka-word` (Mode H)
