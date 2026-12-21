---
name: sitaka-doi
description: >-
  Mode C — DOI Verification (/sitaka-doi). Use when verifying a single DOI,
  paper URL, or explicit citation to produce a compact Metadata Integrity Card,
  check retraction status and OA PDF reachability, and generate ready-to-copy
  APA 7th, Chicago 17th, and BibTeX citations via sitaka-mcp verify_doi.
---

# /sitaka-doi — Mode C: DOI Verification

Verify a single scholarly work against official bibliographic metadata and emit a compact, zero-hallucination **Metadata Integrity Card** with zero provider-log bloat. **Execution backend:** call `sitaka-mcp` `verify_doi(doi, include_citations=true, verbose=false)` (or `resolve_identifier` for PMID/PMCID/arXiv IDs). Use `verbose=true` only when debugging registry HTTP errors.

## 1. Verification Procedure

1. **Canonicalize Identifier:** Strip URL prefixes (`https://doi.org/`, `http://dx.doi.org/`, whitespace, trailing punctuation) to extract the canonical lowercase DOI (`10.xxxx/...`).
2. **Verify via `verify_doi`:** Pass optional `expected_title`, `expected_author`, or `expected_year` if the user supplied a claim to check for metadata mismatch.
3. **Inspect Integrity Signals:**
   - Surface retraction/notice status **with `retraction_source`** (`crossref+openalex`, `crossref`, `openalex_only`, or `unavailable`) on the first line.
   - Report OA PDF link plus live probe status (`oa_pdf_probe`: HTTP code / reachable) or mark `Paywalled / No OA PDF verified`.
   - Include verbatim abstract only when returned by a verified source; otherwise mark `Unavailable in metadata`.
   - Never print per-provider timing tables or raw HTTP error logs unless `verbose=true` was requested.

## 2. Required Output: Compact Metadata Integrity Card

**[VERIFIED | PARTIAL | RETRACTED | METADATA_MISMATCH | UNVERIFIED]** · `10.xxxx/...` ([DOI](https://doi.org/...)) · Retraction: `<none | retracted>` (`<retraction_source>`)

- **Title:** Exact title
- **Authors:** Complete author list
- **Publication:** Venue · Year · Vol(Issue):Pages · Publisher (`unavailable in metadata` if missing)
- **Access:** OA PDF ([PDF](https://...) · HTTP status) | Citations: N (source)
- **Sources:** `<ok>` (404: `<not_found>`)

> **Abstract (Verbatim):** Verbatim abstract or `Unavailable in metadata`

- **APA 7th:** Full reference | In-text: `(...)`
- **Chicago 17th:** Full note | Short: `<short_note>`
- **BibTeX:**
```bibtex
...
```

## 3. Integrity Rules

- Never guess missing volume, issue, page numbers, publisher, or author initials — omit or mark `unavailable in metadata`.
- If the DOI does not resolve or `mismatch_report.has_mismatch` is true, explicitly flag **Metadata Mismatch** and do not certify the citation.
- Keep `retraction_source` visible whenever `crossref` is absent (e.g., `openalex_only` for non-Crossref prefixes like `10.22034/`).

## 4. Scope Boundaries & Handoffs (Zero Overlap)

- Two or more references, or claim checking against full text → `/sitaka-audit`
- Choosing sources for a claim → `/sitaka-cite` · downloading the PDF → `/sitaka-extract` · other citation styles → `/sitaka-mendeley`
