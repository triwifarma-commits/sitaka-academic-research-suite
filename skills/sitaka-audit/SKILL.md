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

- Never invent verification outcomes, DOIs, author names, publication years, or entailment verdicts; every status (`VERIFIED`, `MISMATCH`, `NOT_FOUND`, `SUPPORTED`, `UNSUPPORTED`, `UNCHECKABLE`) must come from programmatic script output or direct full-text inspection.
- For reference-only inputs without attributed body claims, skip full-text claim entailment and report bibliography metadata integrity only.
- Require `uv` on PATH (`uv --version`) to execute bundled scripts; if `uv` is missing, stop and inform the user.

## 2. Four-Phase Audit Pipeline

Load [references/audit_workflow.md](./references/audit_workflow.md) and [references/schemas.md](./references/schemas.md) for full CLI flags, JSON schemas (`extraction.schema.json`, `verification.schema.json`, `fact_check.schema.json`), and web-search fallback rules ([references/web_search.md](./references/web_search.md)).

1. **Phase 1 — Manuscript / Reference Extraction:**
   - Convert PDF manuscripts to Markdown via `uv run scripts/pdf_to_markdown.py` when needed, then extract structured references and attributed claims via `uv run scripts/chunked_extraction.py` and validate against `references/extraction.schema.json` using `uv run scripts/validate_output.py`.
2. **Phase 2 — Bibliography Metadata & Existence Verification:**
   - Run `uv run scripts/lookup_refs.py`, `uv run scripts/check_existence.py`, and `uv run scripts/compare_refs.py` against CrossRef/OpenAlex (optionally enriched with `sitaka-mcp` `verify_doi` / `search_papers` for edge cases or retractions). Apply modifier `M04` (`verify_doi`/`resolve_identifier`) for DOI/dataset checks and `M02` (`shamela-mcp`) whenever the bibliography cites classical Arabic/Islamic books.
   - Flag fabricated/ghost references, author/year/venue discrepancies, and `RETRACTED` works explicitly.
3. **Phase 3 — Full-Text Claim Fact-Checking (Attributed Claims Only):**
   - Acquire full-text OA PDFs of cited sources (delegate to `/sitaka-extract` `scripts/get_papers.py` or OA URLs from Phase 2).
   - Run `uv run scripts/check_claims_against_fulltext_pdf.py` to test whether each cited paper actually supports the attributed claim in the manuscript.
4. **Phase 4 — Deliverable & Optional Sidecar Viewer:**
   - **Standalone Default (Always):** Return a structured Markdown Audit Report (Summary counts, Verified/Mismatched/Fabricated Reference Table, Claim Fact-Check Table with verbatim evidence quotes, and Actionable Fixes) plus validated JSON artifacts.
   - **Optional Interactive UI:** If the `scientific-literature` plugin's `citations_viewer_mcp` server is available, follow `citation_check_viewer` to call `load_audit` for visual PDF highlighting. Never fail or block if the sidecar is unavailable.

## 3. Scope Boundaries & Handoffs (Zero Overlap)

- Single DOI/URL metadata card → `/sitaka-doi` (Mode C)
- Patching missing or replacement citations into a draft → `/sitaka-cite` (Mode B; emits Academic Reading View + Layer 2 report)
- Broad literature discovery to replace invalid sources → `/sitaka-research` (Mode A)
- Bulk PDF/supplement download & structured extraction → `/sitaka-extract` (Mode J)
- Substantive manuscript revision after audit findings → `/sitaka-gap` (Mode D)
