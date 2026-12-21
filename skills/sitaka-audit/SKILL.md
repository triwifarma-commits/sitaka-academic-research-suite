---
name: sitaka-audit
description: >-
  Mode I — Bibliography Audit & Claim Fact-Checking (/sitaka-audit). Audit
  academic manuscripts or standalone reference lists by extracting references
  and attributed claims, verifying metadata via CrossRef/OpenAlex and Sitaka
  providers to detect fabricated citations, and fact-checking attributed claims
  against downloaded full-text PDFs.
---

# /sitaka-audit — Mode I: Bibliography Audit & Claim Fact-Checking

Single Sitaka authority for **bulk reference integrity auditing** and **claim-to-source entailment verification** against full-text PDFs. Complements `/sitaka-doi` (single-DOI card) and `/sitaka-cite` (patching missing citations into a draft).

## 1. Zero-Hallucination Audit Guardrails

- **Single-DOI Fast-Path (Auto-Route Before `uv` Gate):** If the input is a single DOI, paper URL, or standalone identifier (PMID/PMCID/arXiv) without a manuscript or multi-reference list, skip the `uv` check and 4-phase pipeline. Execute `/sitaka-doi` (Mode C) directly via `sitaka-mcp` `verify_doi` (or `resolve_identifier`) to emit a compact Metadata Integrity Card, prefixed with a 1-line note: *`Jalur cepat: 1 DOI terdeteksi — dialihkan ke /sitaka-doi (tanpa pipeline uv).`*
- Never invent verification outcomes, DOIs, author names, publication years, or entailment verdicts; every status (`VERIFIED`, `MISMATCH`, `NOT_FOUND`, `RETRACTED`, `SUPPORTED`, `UNSUPPORTED`, `UNCHECKABLE`) must come from programmatic script output, `verify_doi`, `shamela-mcp`, or direct full-text inspection.
- For reference-only inputs without attributed body claims, skip full-text claim entailment and report bibliography metadata integrity only.
- Require `uv` on PATH (`uv --version`) to execute bundled scripts for multi-reference or manuscript audits; if `uv` is missing, stop and inform the user.

## 2. Four-Phase Audit Pipeline

Load [references/audit_workflow.md](./references/audit_workflow.md) and [references/schemas.md](./references/schemas.md) for full CLI flags, JSON schemas (`extraction.schema.json`, `verification.schema.json`, `fact_check.schema.json`), and web-search fallback rules ([references/web_search.md](./references/web_search.md)).

1. **Phase 1 — Input Preparation & Extraction (`extraction.json`; `<SKILL_DIR>` is this skill's directory):**
   - **DOCX:** Run `python <SKILL_DIR>/scripts/docx_to_markdown.py --input <file.docx> --output <manuscript.md>` to extract body text, tables, `word/footnotes.xml`, and `word/endnotes.xml`. Explicitly note if `footnotes=0` (plain-text inline notes instead of native Word XML footnotes).
   - **PDF:** Run `uv run <SKILL_DIR>/scripts/pdf_to_markdown.py`.
   - **Extraction & Lookup:** Run `uv run <SKILL_DIR>/scripts/check_existence.py --input_file <input> --output_dir <dir>` (supports English and Indonesian bibliography headings such as `Daftar Pustaka`, `Referensi`, `Kepustakaan`, `Sumber Rujukan` in `chunked_extraction.py`) and validate outputs against schemas via `uv run <SKILL_DIR>/scripts/validate_output.py`.
2. **Phase 2 — Metadata, DOI Sweep & Classical Verification (`verification.json`):**
   - **Phase 2A — Parallel DOI Sweep (Mandatory for ALL DOIs):** Call `sitaka-mcp` `verify_doi` in parallel for **every** DOI extracted in `extraction.json`, including books/reports marked `SKIPPED` by `check_existence.py` (`M04`). Flag `NOT_FOUND` (HTTP 404), `WRONG_BOOK` / `METADATA_MISMATCH` (title/author/year discrepancies), and `RETRACTED` works explicitly.
   - **Phase 2B — Non-DOI & Classical Heritage (`M02`):** Use `shamela-mcp` (`shamela_find` / `shamela_open`) whenever classical Arabic/Islamic books are cited to verify not only book existence but also **exact chapter, page, and quote attribution**. Use `search_web` only for remaining unverified non-DOI books/reports.
3. **Phase 3 — Full-Text Claim Fact-Checking (Attributed Claims Only):**
   - Skip if `extraction.json` contains zero checkable attributed claims (`directly_verifiable: true` and `unambiguously_attributed: true`).
   - **Hand PDF acquisition to `/sitaka-extract`:** give it the verified DOIs/IDs of claim-grounding sources and ask for OA PDFs plus a completeness label per file. Save each `full_text` PDF as `ref-N.pdf`; mark claims `UNCHECKABLE` when the label is `preview_suspected` or `scanned_or_ocr_needed`, or when no PDF was found.
   - Run `uv run <SKILL_DIR>/scripts/check_claims_against_fulltext_pdf.py` to test whether each cited paper actually supports the attributed claim.
4. **Phase 4 — 2-Layer Deliverable & Optional Sidecar Viewer:**
   - **Layer 1 — Chat Summary (Concise):** Total counts (`VERIFIED`, `MISMATCH`, `NOT_FOUND`, `RETRACTED`, `UNCHECKABLE`), critical findings only, version-diff status when 2 drafts are compared, clickable link to `audit_report.md`, and recommended next action.
   - **Layer 2 — Full Report Artifact (`audit_report.md` + Validated JSON):** Executive summary table, complete DOI audit table, non-DOI/Shamela/local-source table, claim fact-check table with verbatim evidence quotes, citation diff across draft versions (if >1 file), and prioritized actionable fixes — alongside validated `extraction.json`, `verification.json`, and `fact_check.json` (when Step 3 ran).
   - **Optional Interactive UI:** If `citations_viewer_mcp` is available, follow `citation_check_viewer` to call `load_audit` for visual PDF highlighting. Never fail or block if unavailable.

## 3. Scope Boundaries & Handoffs (Zero Overlap)

- Single DOI/URL metadata card → `/sitaka-doi` (Mode C; auto-routed via fast-path above when passed to `/sitaka-audit`)
- Patching missing or replacement citations into a draft → `/sitaka-cite` (Mode B; emits Academic Reading View + Layer 2 report)
- Broad literature discovery to replace invalid sources → `/sitaka-research` (Mode A)
- PDF/supplement download, completeness check & structured extraction → `/sitaka-extract` (Mode J)
- Substantive manuscript revision after audit findings → `/sitaka-gap` (Mode D)
