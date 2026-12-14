---
name: sitaka-research
description: >-
  Mode A — Master Literature Research (/sitaka-research). Use for structured
  academic literature surveys, thematic clustering, 4-gate evidence screening,
  and consensus synthesis with zero-hallucination citations across Sitaka's 25
  providers and 9 MCP servers (including Maktabah Shamela for classical Arabic &
  Islamic texts).
---

# /sitaka-research — Mode A: Master Literature Research

Run an evidence-driven, auditable literature review using Sitaka's 4 Quality Gates and zero-hallucination citation standards. **Execution backend:** use `sitaka-mcp` (`search_papers`) or `sitaka-research search --json` across the 25 providers first, escalating to specialized MCPs (`pubmed-mcp`, `arxiv-mcp-server`, `openalex-mcp`, `scix-mcp`, `hal-mcp`, `paper-search-mcp`, `serpapi-mcp`, `shamela-mcp`) for full-text/LaTeX, classical heritage texts, or native deep dives.

- **Classical Arabic & Islamic Texts (`shamela-mcp` / `sitaka-research shamela`):** For tafsir, hadith, fiqh, usul al-fiqh, aqidah, sira, classical history, or Arabic grammar/rhetoric, query `shamela-mcp` (`shamela_find` / `shamela_open_many`) or `sitaka-mcp` (`shamela_search` / `shamela_open`) before answering from memory, and cite every supporting page with its book title, page number, and clickable `https://shamela.ws/book/{book_id}/{page_id}` URL.

## 1. Query Formulation & Anti-Noise Guards

1. **`USER QUERY != SEARCH QUERY`:** Parse domain, subdomain, jurisdiction/scope, core entities, and research problem first. Expand academic synonyms across relevant languages (English, Indonesian, classical/domain-specific terms).
2. **Faceted Multi-Query Decomposition:** For cross-disciplinary topics (e.g., classical philosophy/theology intersected with modern AI or science), split into separate facet queries (foundational corpus + contemporary corpus) and synthesize the intersection rather than issuing one overly narrow query.
3. **Domain Isolation:** Keep searches anchored to the target discipline so polysemous terms do not pull unrelated fields.

## 2. Three-Layer Deduplication & 4 Quality Gates

Deduplicate candidates in three layers: **Canonical DOI** (lowercase `10.xxxx/...` without URL prefix) → **Normalized Title** → **Fuzzy Title + Year**.

Screen every unique candidate through 4 gates:
1. **Gate 1 — Domain Gate:** Reject off-topic cross-disciplinary matches (including name-only matches from unrelated domains).
2. **Gate 2 — Metadata Gate:** Require consistent bibliographic fields (`VERIFIED` requires complete, registry-confirmed metadata).
3. **Gate 3 — Relevance Gate:** Evaluate semantic alignment to the research question.
4. **Gate 4 — Evidence Gate:** Verify substantive empirical, legal, clinical, or methodological evidence rather than title-only mentions.

Classify every item transparently as **`VERIFIED`**, **`PARTIAL`**, or **`EXCLUDED`**.

## 3. Required 6-Section Master Report Structure

1. **Executive Summary & Consensus Synthesis:** Points of consensus, key debates/inconsistencies, anomalies, and open gaps.
2. **Thematic Clusters:** Group validated papers into coherent sub-themes with Study Snapshots (focus, object, method/basis, key finding).
3. **Relevance & Validity Table:** Ranked matrix (`Authors/Year | Title | Venue | Status | DOI/ID | OA PDF | Key Takeaway`).
4. **Selected Abstracts:** Verbatim abstracts (never fabricated or silently truncated; mark `PARTIAL` or `UNAVAILABLE` when incomplete).
5. **Verified References (APA 7th):** Complete bibliographic list derived strictly from verified metadata (offer Chicago/IEEE/MLA on request).
6. **Excluded Papers & Audit Metrics:** Report transparency counts (`Harvested`, `Unique`, `Validated`, `Synthesis-Ready`) and brief exclusion reasons.

## 4. Integrity Rules

- Never invent DOIs, authors, years, venues, or abstracts.
- Surface retraction warnings prominently and never cite a retracted paper as supporting evidence.
- When expanding an existing multi-chapter matrix, append new sequential reference IDs without overwriting verified entries.
