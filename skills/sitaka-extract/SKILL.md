---
name: sitaka-extract
description: >-
  Mode J — Full-Text Acquisition, PDF Decomposition & Dataset Curation
  (/sitaka-extract). Download academic papers and supplements (PDF, XML, TeX,
  figures), decompose PDFs and supplementary files (.xlsx, .csv, .docx, .zip)
  into structured text/tables/bounding-box provenance, and curate verified
  structured datasets (JSON/CSV/Excel) from multi-paper collections.
---

# /sitaka-extract — Mode J: Full-Text Acquisition, Decomposition & Dataset Curation

Unified Sitaka pipeline for turning paper identifiers or local PDFs into **downloaded full texts**, **structured text/table/figure manifests**, and **provenance-verified scientific datasets**. You may enter at any phase depending on the user's input.

## 1. Zero-Hallucination Extraction Guardrails

- Every extracted measurement, value, or annotation MUST carry a verbatim source evidence quote and verifiable provenance (page/section, table/cell coordinate, or bounding box via `verify_provenance.py`).
- Never guess missing values, units, or sample sizes; mark absent fields `null` or `not_reported`.
- **Prerequisite Gate (`/sitaka-research` First):** Do not use this mode for broad literature search or topic discovery. If the user supplies a topic without DOIs, arXiv IDs, PMIDs, PMCIDs, or local PDFs, **auto-run `/sitaka-research` (Mode A) first** to produce verified DOIs/IDs, then pass them into `get_papers.py`.
- Require `uv` on PATH (`uv --version`) to run bundled scripts; configure `OPENALEX_API_KEY` optionally for higher OpenAlex full-text download reliability.

## 2. Three-Phase Extraction Pipeline

Load the phase-specific reference guide before running scripts so exact CLI flags and schemas are followed:

1. **Phase 1 — Full-Text & Supplement Download** ([references/download_guide.md](./references/download_guide.md)):
   - Download PDFs, XMLs, LaTeX sources, figures, and supplements from arXiv, OpenAlex, PMC, and publishers:
     ```bash
     uv run scripts/get_papers.py --help
     ```
   - Supports DOIs, arXiv IDs, PMCIDs, PMIDs, and OpenAlex IDs (backed by `arxiv.py`, `openalex.py`, `pmc.py`, `publisher.py`, `paper.py`, `common.py`). Route OA full-text acquisition by domain modifier from `/sitaka-research`: prioritize `pmc`/`europe_pmc` for `D09`–`D11`, `arxiv` for `D13`–`D14`, and `shamela-mcp` for `M02`.
2. **Phase 2 — PDF & Supplement Decomposition** ([references/processing_guide.md](./references/processing_guide.md)):
   - Decompose a downloaded paper folder or individual PDF / supplement (`.xlsx`, `.xls`, `.csv`, `.tsv`, `.docx`, `.doc`, `.zip`) into text segments, layout-preserved tables, cropped figure PNGs, and `paper_manifest.json` with normalized `[0, 1]` bounding boxes:
     ```bash
     uv run scripts/process_paper.py --paper_dir <dir>
     ```
3. **Phase 3 — Structured Dataset Curation & Provenance Verification** ([references/curation_schema_guide.md](./references/curation_schema_guide.md)):
   - Define a strict extraction schema, extract records across single or multi-paper collections (using subagent delegation for large batches), and run programmatic provenance verification:
     ```bash
     uv run scripts/verify_provenance.py --help
     ```
   - Export verified outputs as `.json`, `.csv`, or `.xlsx`.

## 3. Deliverable & Optional Sidecar Viewer

- **Standalone Default (Always):** Deliver the downloaded/processed directory summary, structured dataset file (`.json`/`.csv`/`.xlsx`), and provenance verification summary (verified count, unverified/flagged rows, skipped papers).
- **Optional Interactive UI:** If the `scientific-literature` plugin's `dataset_viewer` MCP server is available, follow `curated_dataset_viewer` (`open_run` / `update_run`) to display the interactive filterable table. Never fail or block if the sidecar is unavailable.

## 4. Scope Boundaries & Handoffs (Zero Overlap)

- Broad paper discovery & screening → `/sitaka-research` (Mode A)
- Bulk bibliography audit & claim fact-checking → `/sitaka-audit` (Mode I)
- Drafting IMRaD manuscripts or comparative tables from curated datasets → `/sitaka-write` (Mode E; skips Pre-Write B2 PDF download)
- Prose polish & anti-AI-slop audit → `/sitaka-polish` (Mode F)
- Final `.md` compilation & lossless 1-column A4 `.docx` export → `/sitaka-word` (Mode H)
