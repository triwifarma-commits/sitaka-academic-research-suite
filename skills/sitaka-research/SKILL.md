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

- **MCP Fallback Reality:** In sessions where standalone MCP servers (`pubmed-mcp`, `arxiv-mcp-server`, `openalex-mcp`, `scix-mcp`, `hal-mcp`, `paper-search-mcp`, `serpapi-mcp`) are not mounted, treat `sitaka-mcp` (`search_papers`, `resolve_identifier`, `verify_doi`, `supp_ai_lookup`, `shamela_search`/`shamela_open`) as the authoritative unified execution backend. Do not invent or assume unmounted MCP tools.
- **Classical Arabic & Islamic Texts (`shamela-mcp` / `sitaka-research shamela`):** For tafsir, hadith, fiqh, usul al-fiqh, aqidah, sira, classical history, or Arabic grammar/rhetoric—and whenever an **English query** or topic touches or references classical Arabic books—proactively suggest or query `shamela-mcp` (`shamela_find` / `shamela_open_many`) or `sitaka-mcp` (`shamela_search` / `shamela_open`) before answering from memory, and cite every supporting page with its book title, page number, and clickable `https://shamela.ws/book/{book_id}/{page_id}` URL.

## 1. Query Formulation, Provider Routing & Anti-Noise Guards

1. **`USER QUERY != SEARCH QUERY`:** Parse domain, subdomain, jurisdiction/scope, core entities, and research problem first. Expand academic synonyms across relevant languages (English, Indonesian, classical/domain-specific terms).
2. **Faceted Multi-Query Decomposition:** For cross-disciplinary topics (e.g., classical philosophy/theology intersected with modern AI or science), split into separate facet queries (foundational corpus + contemporary corpus) and synthesize the intersection rather than issuing one overly narrow query.
3. **Domain Isolation & Syntax Adaptation:** Keep searches anchored to the target discipline so polysemous terms do not pull unrelated fields. Send **short, clean English keyword queries (no mixed-language quoted booleans)** to technical/biomedical providers (`pubmed`, `pmc`, `europe_pmc`, `biorxiv`, `scopus`, `arxiv`, `dblp`); restrict **Indonesian/local-language phrases** to multidisciplinary providers (`google_scholar`, `openalex`, `crossref`, `zenodo`, `doaj`).
4. **Strict Faceted Provider & MCP Routing (`D00`–`D15` + `M01`–`M04`):** Never broadcast raw queries blindly to all 25 providers. For cross-disciplinary topics, split into **1 facet per domain** (`[Domain A] + [Domain B] + [Modifier]`); each facet queries ONLY its own **Allowlist + Core Backbone**:
   - **Core Backbone (always active):** `openalex`, `crossref`, `semantic_scholar`, `google_scholar` (+ Phase-2 enrichers: `unpaywall` for OA PDF, `opencitations` for citation counts).
   - **Optional Premium Multidisciplinary (if key/access available):** `scopus` (prefer short English query), `springer_nature` (`NEEDS_API_KEY`), `web_of_science` (`NEEDS_API_KEY`).
   - **15 Canonical Domains + `D00` Safe Fallback:**

     | ID | Domain Kanonik | Allowlist Spesialis (+ Core Backbone) | Explicit Exclusion Guard | MCP (`Active Now` / `When Mounted`) |
     |---|---|---|---|---|
     | `D00` | **Safe Fallback / Uncategorized** *(Pass-1 discovery)* | `openaire`, `zenodo`, `doaj`, `core` | `pubmed`, `pmc`, `biorxiv`, `nasa_ads`, `dblp`, `ieee_xplore`, `shamela-mcp`, `datacite` | `sitaka-mcp` (`search_papers`) -> auto-reclassify from top 10–15 venues/fields for Pass-2 (`D00 -> Dxx`) |
     | `D01` | **Philosophy, Ethics & Logic** | `hal`, `openaire`, `doaj`, `core`, `zenodo` | `pubmed`, `pmc`, `europe_pmc`, `biorxiv`, `nasa_ads`, `dblp`, `ieee_xplore`, `datacite` | `sitaka-mcp` / `hal-mcp`, `openalex-mcp` |
     | `D02` | **Humanities, History & Literature** | `hal`, `openaire`, `doaj`, `core`, `zenodo` | `pubmed`, `pmc`, `europe_pmc`, `biorxiv`, `nasa_ads`, `dblp`, `ieee_xplore`, `datacite` | `sitaka-mcp` / `hal-mcp`, `openalex-mcp` |
     | `D03` | **Islamic Studies & Classical Arabic** | `hal`, `doaj`, `openaire`, `zenodo` | `pubmed`, `pmc`, `biorxiv`, `nasa_ads`, `dblp`, `ieee_xplore`, `datacite` | `shamela-mcp` (`shamela_find`/`shamela_open_many`) + `sitaka-mcp` (`shamela_search`/`shamela_open`) |
     | `D04` | **Linguistics, Language & Translation** | `hal`, `eric`, `doaj`, `openaire`, `core` | `pubmed`, `pmc`, `biorxiv`, `nasa_ads`, `ieee_xplore`, `datacite` | `sitaka-mcp` / `hal-mcp`, `openalex-mcp` |
     | `D05` | **Law, Governance & Public Policy** | `doaj`, `zenodo`, `openaire`, `hal`, `core` | `pubmed`, `pmc`, `biorxiv`, `nasa_ads`, `dblp`, `ieee_xplore` | `sitaka-mcp` / `serpapi-mcp`, `openalex-mcp` |
     | `D06` | **Economics, Business & Finance** | `doaj`, `openaire`, `zenodo`, `core`, `hal` | `pubmed`, `pmc`, `biorxiv`, `nasa_ads`, `eric`, `shamela-mcp` | `sitaka-mcp` / `openalex-mcp`, `serpapi-mcp` |
     | `D07` | **Social Sciences, Media & Cultural Studies** | `doaj`, `openaire`, `zenodo`, `hal`, `core` | `pubmed`, `pmc`, `biorxiv`, `nasa_ads`, `dblp`, `ieee_xplore` | `sitaka-mcp` / `openalex-mcp`, `serpapi-mcp` |
     | `D08` | **Psychology, Behavioral Science & Education** | `eric`, `doaj`, `openaire`, `zenodo`, `plos` | `nasa_ads`, `dblp`, `ieee_xplore`, `shamela-mcp` *(unless Islamic psych/education)* | `sitaka-mcp` / `openalex-mcp`, `serpapi-mcp` |
     | `D09` | **Biomedical, Clinical & Neuroscience** | `pubmed`, `pmc`, `europe_pmc`, `biorxiv`, `plos` | `nasa_ads`, `eric`, `dblp`, `ieee_xplore`, `shamela-mcp` *(unless bioethics/fiqh medis)* | `sitaka-mcp` / `pubmed-mcp` |
     | `D10` | **Public Health, Epidemiology & Health Policy** | `pubmed`, `pmc`, `europe_pmc`, `plos`, `doaj`, `zenodo` | `nasa_ads`, `dblp`, `ieee_xplore`, `shamela-mcp` | `sitaka-mcp` / `pubmed-mcp`, `openalex-mcp` |
     | `D11` | **Life Sciences, Agriculture & Ecology** | `pubmed`, `europe_pmc`, `biorxiv`, `plos`, `openaire`, `zenodo` | `nasa_ads`, `eric`, `dblp`, `ieee_xplore`, `shamela-mcp` | `sitaka-mcp` / `pubmed-mcp`, `openalex-mcp` |
     | `D12` | **Earth, Environment & Sustainability** | `openaire`, `zenodo`, `plos`, `doaj`, `core`, `europe_pmc` | `eric`, `dblp`, `shamela-mcp`, `biorxiv` *(unless molecular ecology)* | `sitaka-mcp` / `openalex-mcp`, `scix-mcp` |
     | `D13` | **Physics, Chemistry, Math & Space** | `nasa_ads`, `arxiv`, `core`, `zenodo` | `pubmed`, `pmc`, `biorxiv`, `eric`, `shamela-mcp` | `sitaka-mcp` / `scix-mcp`, `arxiv-mcp-server` |
     | `D14` | **CS, AI, Data, Engineering & HCI** | `arxiv`, `core`, `ieee_xplore` *(if key)*, `dblp` *(if not blocked)* | `pubmed`, `pmc`, `biorxiv`, `eric`, `nasa_ads` *(unless astrophysics)*, `shamela-mcp` | `sitaka-mcp` / `arxiv-mcp-server`, `paper-search-mcp` |
     | `D15` | **Architecture, Urban Studies, Design & Media Arts** | `hal`, `openaire`, `zenodo`, `doaj`, `core` | `pubmed`, `pmc`, `biorxiv`, `nasa_ads`, `dblp`, `shamela-mcp` | `sitaka-mcp` / `hal-mcp`, `openalex-mcp` |

   - **4 Query Type Modifiers (`M01`–`M04`):**
     - `M01` **`REGIONAL_ID`:** Indonesian/local phrases only to `google_scholar`, `openalex`, `crossref`, `zenodo`, `doaj`; short English translation to specialists.
     - `M02` **`CLASSICAL_ARABIC`:** Arabic/Islamic heritage or **English queries referencing classical Arabic books** → suggest/add `shamela-mcp` (`shamela_find`/`shamela_open_many`) or `sitaka-mcp` (`shamela_search`/`shamela_open`).
     - `M03` **`SUPP_INTERACTION`:** Supplement/drug/herbal interactions → add `sitaka-mcp` (`supp_ai_lookup`) alongside `D09`/`D10`.
     - `M04` **`DATASET_DOI`:** Datasets, research software, or DOI/ID resolution → enable `datacite`, `zenodo`, `openaire` + `resolve_identifier`/`verify_doi`.

5. **Mandatory Pre-Search Routing Plan:** Right before calling `search_papers`, output a concise **Routing Plan** block (no confirmation wait required):
   `Facet | Domain Code | Modifier | Query (adapted) | Providers Allowlist | Excluded | MCP`
   For `D00` fallback queries, record any automatic Pass-2 reclassification (`D00 -> Dxx`) in both the Routing Plan and Section 6 Audit Metrics.
6. **Adaptive Depth Limits & Auto-Escalation:**
   - Default `limit`: **`5–10`** per provider for Core Backbone; **`10–15`** per provider for Domain Specialists.
   - If key targeted providers return **`0` hits** or insufficient unique candidates for a facet, **auto-escalate `limit` up to `30`** and/or simplify the query syntax before giving up on that provider.

## 2. Three-Layer Deduplication & 4 Quality Gates

Deduplicate candidates in three layers: **Canonical DOI** (lowercase `10.xxxx/...` without URL prefix) → **Normalized Title** → **Fuzzy Title + Year**.

Screen every unique candidate through 4 gates:
1. **Gate 1 — Domain Gate:** Reject off-topic cross-disciplinary matches (including name-only matches from unrelated domains).
2. **Gate 2 — Metadata Gate:** Require consistent bibliographic fields (`VERIFIED` requires complete, registry-confirmed metadata).
3. **Gate 3 — Relevance Gate:** Evaluate semantic alignment to the research question.
4. **Gate 4 — Evidence Gate:** Verify substantive empirical, legal, clinical, or methodological evidence rather than title-only mentions.

Classify every item transparently as **`VERIFIED`**, **`PARTIAL`**, or **`EXCLUDED`**.

## 3. Required Output Split & 6-Section Master Report Structure

### Dual Delivery Format (Chat vs. Saved Matrix File)
- **Saved Matrix File (always full):** Write the complete 6-section Master Report to `./sitaka_output/research/YYYY-MM-DD_<slug>.md` relative to the active workspace/CWD (or the workspace `AGENTS.md` override folder if defined).
- **Chat Response (compact):** Present only **(1)** clickable link to the saved `.md` file, **(2)** Pre-Search Routing Plan summary, **(3)** Executive Synthesis & Key Debates/Gaps, **(4)** Audit Metrics (including provider status), and **(5)** **Handoff & Next Steps** block (ready OA DOIs for `/sitaka-extract` via `--input_json_path`, default `artikel_bersih.md` + `check` for previews/scans; or `/sitaka-gap`, `/sitaka-write`).

### 6-Section Master Report Structure (inside the `.md` file)
1. **Executive Summary & Consensus Synthesis:** Points of consensus, key debates/inconsistencies, anomalies, and open gaps.
2. **Thematic Clusters:** Group validated papers into coherent sub-themes with Study Snapshots (focus, object, method/basis, key finding).
3. **Relevance & Validity Table:** Ranked matrix:
   `Authors/Year | Title | Venue | Study Type | Citations | Relevance Tier | Status | DOI/ID | OA PDF | Key Takeaway`
   - **`Study Type`:** tag exact method (e.g., `RCT`, `fMRI`, `SPECT`, `Mixed-Methods`, `Survey`, `Systematic Review`, `Legal Normative`, `Theoretical`). Always add an explicit **`[PREPRINT]`** badge for non-peer-reviewed preprints (`PsyArXiv`, `OSF`, `arXiv`, `bioRxiv`, `medRxiv`, `SSRN`).
   - **`Relevance Tier`:** `Direct (0.85–1.00)`, `Contextual (0.70–0.84)`, or `Theoretical (0.50–0.69)`.
4. **Selected Abstracts (Complete & Collapsible):** Include **all** `VERIFIED` verbatim abstracts (never fabricated or silently truncated; mark `PARTIAL` or `UNAVAILABLE` when incomplete). Wrap each abstract inside a collapsible Markdown `<details><summary>Author (Year) — DOI</summary>...</details>` block so completeness stays 100% while the file remains readable. If `verify_doi` returns `abstract: null` but `search_papers` returned a verbatim abstract for the same canonical DOI, retain that abstract and label it **`PARTIAL/VERIFY`** rather than discarding it silently.
5. **Verified References (APA 7th):** Complete bibliographic list derived strictly from verified metadata (offer Chicago/IEEE/MLA on request).
6. **Excluded Papers, Audit Metrics & Handoff:**
   - Transparency counts (`Harvested`, `Unique`, `Validated`, `Synthesis-Ready`), brief exclusion reasons, and a **provider status summary** (`active` with hit counts, `0-hit`, `blocked`, `skipped_missing_key`, plus any `D00 -> Dxx` reclassification).
   - **Handoff & Next Steps** block listing ready OA DOIs for `/sitaka-extract` (pass via `--input_json_path`, default `artikel_bersih.md` + `academic_helper.py check`), gap-mapping prompt for `/sitaka-gap`, and drafting trigger for `/sitaka-write` *(matrix skips Stage 1 research; proceeds to verify_doi/Gap D1/Outline Lock)*.

## 4. Integrity Rules

- Never invent DOIs, authors, years, venues, or abstracts.
- Surface retraction warnings prominently and never cite a retracted paper as supporting evidence.
- When expanding an existing multi-chapter matrix, append new sequential reference IDs without overwriting verified entries.
