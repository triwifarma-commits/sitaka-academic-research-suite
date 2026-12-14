---
name: sitaka-doi
description: >-
  Mode C — DOI Verification (/sitaka-doi). Use when verifying a single DOI,
  paper URL, or explicit citation to produce an official metadata integrity
  card, check retraction status, confirm open-access PDF availability, and
  generate verified dual citations via Sitaka's 25 providers and 9 MCP servers.
---

# /sitaka-doi — Mode C: DOI Verification

Verify a single scholarly work against official bibliographic metadata and emit a clean, zero-hallucination **Metadata Integrity Card**. **Execution backend:** resolve via `sitaka-mcp` (`search_papers`) or `sitaka-research search "<doi>" --providers crossref openalex unpaywall opencitations --json` (plus `pubmed-mcp` / `arxiv-mcp-server` when inspecting full text).

## 1. Verification Procedure

1. **Canonicalize Identifier:** Strip URL prefixes (`https://doi.org/`, `http://dx.doi.org/`, whitespace, trailing punctuation) to extract the canonical lowercase DOI (`10.xxxx/...`).
2. **Inspect Official Registry Metadata:** Confirm exact title, author list, publication year, container journal/book, volume, issue, page range, publisher, and document type.
3. **Check Integrity & Access Signals:**
   - Flag any **retraction**, **expression of concern**, or **corrigendum** status prominently at the top of the card.
   - Check open-access PDF availability and record the exact verified link (or mark `Paywalled / No OA PDF verified`).
   - Include verbatim abstract only when returned by a verified source; otherwise mark `Abstract unavailable in metadata`.

## 2. Required Output: Official Metadata Integrity Card

Present the result using this compact, auditable structure:
- **Verification Status:** `VERIFIED` | `PARTIAL` | `UNVERIFIED` | `RETRACTED`
- **Canonical DOI:** `10.xxxx/...` (clickable `https://doi.org/...`)
- **Bibliographic Fields:** Title, Authors, Year, Venue, Volume(Issue):Pages, Publisher
- **Access & Metrics:** OA PDF URL (if verified), Citation Count (if available)
- **Abstract:** Verbatim abstract or `Unavailable in metadata`
- **Ready-to-Use Citations:**
  - **APA 7th:** Full reference + in-text citation
  - **Chicago 17th (Footnote):** Full note + short note

## 3. Integrity Rules

- Never guess missing volume, issue, page numbers, or author initials — omit or mark `unavailable in metadata`.
- If the DOI does not resolve or returns mismatched metadata compared to the user's title/author claim, explicitly flag the **Metadata Mismatch** and do not certify the citation.
