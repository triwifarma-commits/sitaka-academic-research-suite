# Architecture — Sitaka Academic Research Suite

## 1. Component Overview

```mermaid
flowchart TD
    Clients["AI Agents (10 Platforms) / Antigravity Plugin / Standalone CLI"] --> Entry["SKILL.md, 12 Sitaka Skills & CLI (cli.py)"]
    Clients --> MCP["Built-in MCP Server (mcp_server.py + mcp_prompts.py)"]
    Entry --> SetupCore["Shared Onboarding Core (setup_core.py)"]
    CLIWizard["CLI 4-Stage Wizard (setup_cli.py)"] --> SetupCore
    GuiWizard["Standalone Desktop Window (setup_gui.py)"] --> SetupCore
    MCP --> SetupApp["Setup Wizard MCP App (ui://sitaka/setup-wizard.html)"]
    SetupApp --> SetupCore
    SetupCore --> Env[".env (synced from .env.example) & Host MCP Configs"]

    Entry --> Engine["Async Provider Router (providers/registry.py)"]
    MCP --> Engine
    Engine --> Phase1["Phase 1: 23 Parallel Search Providers"]
    Phase1 --> Dedup["Normalizer & DOI/Title Deduplicator (models.py)"]
    Dedup --> Phase2["Phase 2 Enrichers: Unpaywall + OpenCitations"]
    Phase2 --> Output["JSON / Terminal / Citation Matrix"]

    Entry --> Verify["Exact Resolver & Citations (resolver.py, citations.py)"]
    MCP --> Verify
    Entry --> Companion["Companion Modules (supp_ai.py, shamela.py)"]
    MCP --> Companion
```

## 2. Core Layers
1. **Agent Interface Layer (`SKILL.md`, `skills/`, `gsd/`, `mcp/`, `mcp/antigravity-plugin/`)**
   - Provides portable manifests and a stage-and-swap Setup Wizard (`sitaka-research setup`) across **10 platforms**: Antigravity, Hermes, Claude Code, Codex, Shared Agents (`~/.agents/skills/`), Cursor, Windsurf, Gemini CLI, OpenCode, and GitHub Copilot.
   - Ships **12 Sitaka command skills** (`skills/sitaka` central router + Modes A–K: `sitaka-research`, `sitaka-cite`, `sitaka-doi`, `sitaka-gap`, `sitaka-write`, `sitaka-polish`, `sitaka-publish`, `sitaka-word`, `sitaka-audit`, `sitaka-extract`, `sitaka-mendeley`).
   - Mode G (`sitaka-publish`) uses a 3-gate lifecycle with stdlib-only `skills/sitaka-publish/scripts/manuscript_stats.py` for dual word/character counts, `[^N]` footnote parity, prose dash checks, reference recency/heuristic flags, and blinding-leak detection.
   - Mode I (`sitaka-audit`) supports Single-DOI Fast-Path auto-routing to `/sitaka-doi`, stdlib `.docx` extraction (`docx_to_markdown.py`), Indonesian bibliography headings (`Daftar Pustaka`, `Referensi`, `Kepustakaan`, `Sumber Rujukan`, `Rujukan`), mandatory Parallel DOI Sweep (`verify_doi`), `M02` Shamela attribution checks, and standardized 2-layer output (`audit_report.md` + validated JSON, optional viewer).
   - Mode J (`sitaka-extract`) ships stdlib-only `skills/sitaka-extract/scripts/academic_helper.py` (`check`, `clean`, `find`) for UTF-8-safe completeness classification (`full_text`, `preview_suspected`, `scanned_or_ocr_needed`), PDF artifact sanitization (`U+FFFE`, soft hyphens, wide spaces) + paragraph reflow into YAML-tagged `artikel_bersih.md`, and cross-line verbatim quote lookup with lean on-demand outputs (`artikel_bersih.md` default, `matriks_kutipan.md` on request, optional JSON/CSV/XLSX).
   - Bundles the **Sitaka GSD Suite** (**27 workflows**, **12 methodology skills**, **5 subagent specs**), **10 verified MCP templates** (`sitaka-mcp` built-in stdio server + `pubmed-mcp`, `arxiv-mcp`, `paper-search-mcp`, `serpapi-mcp`, `openalex-mcp`, `hal-mcp`, `scix-mcp`, `shamela-mcp`, `mendeley-mcp`), and a ready-to-deploy **Antigravity plugin bundle** (`mcp/antigravity-plugin/`).
2. **Configuration, Onboarding & Setup Wizard UI (`.env.example`, `config.py`, `setup_core.py`, `setup_cli.py`, `setup_gui.py`, `ui/setup-wizard/`)**
   - Classifies all 25 providers by real-world access model: `free_no_key`, `free_personal_key`, `freemium_key`, `institutional_email_key`, and `paid_only`.
   - `src/sitaka_research/setup_core.py` centralizes canonical `.env` syncing, 3-state live key validation (`VALID`, `INVALID`, `UNVERIFIED`), stage-and-swap 12-skill + GSD installation, Desktop shortcut generation, and atomic multi-platform MCP installation (`*.bak.<timestamp>` backups).
   - `src/sitaka_research/update_check.py` checks GitHub Releases (`releases/latest`) at most once every 24 hours with a 2-second total timeout, 1-hour error backoff, in-memory fallback, and silent offline degradation (`SITAKA_NO_UPDATE_CHECK=1` opt-out; OS-env-only `SITAKA_UPDATE_CACHE_PATH`; executed off the event loop via `asyncio.to_thread` in MCP).
   - Shared across three frontends: the **Standalone Desktop Window** (`src/sitaka_research/setup_gui.py`, default on desktop via `sitaka-research setup` — loopback stdlib HTTP server + Chromium/Edge App Mode `--app=` with browser fallback), the interactive **4-Stage CLI Setup Wizard** (`src/sitaka_research/setup_cli.py` via `--cli` or headless sessions), and the self-contained **Setup Wizard MCP App** (`ui/setup-wizard/` bundled via esbuild + `@modelcontextprotocol/ext-apps` into `src/sitaka_research/ui/setup_wizard.html`).
3. **Two-Phase Async Search Engine (`src/sitaka_research/providers/`)**
   - **Shared HTTP, Locking & Parsing Layer (`http.py`, `parsing.py`, `base.py`):**
     - `request_with_retry()` centralizes bounded `Retry-After` (seconds & HTTP-date) backoff for HTTP `429`/`503` and transient `httpx` network errors (`TimeoutException`, `ConnectError`, `RemoteProtocolError`), while enforcing per-provider timeouts even on shared `httpx.AsyncClient` instances.
     - `LoopBoundLock` scopes async locks per running event loop via `WeakKeyDictionary` so singleton providers (`ArxivProvider` 3s rate-limit throttle, `OpenAIREProvider` OAuth token cache) stay race-free across repeated `asyncio.run()` calls.
     - `BaseProvider` delegates provider-specific status/configuration rules polymorphically (`CrossrefProvider`, `SemanticScholarProvider`, `UnpaywallProvider`), and `Phase2Enricher` formalizes typed Phase-2 DOI enrichment with bounded concurrency semaphores.
   - **Domain-Grouped Provider Modules (with Compatibility Shims):**
     - `general.py` (OpenAlex, Crossref, DOAJ, DBLP, DataCite), `biomedical.py` (PubMed, PMC, Europe PMC, PLOS), `preprints.py` (arXiv, bioRxiv/medRxiv), `repositories.py` (OpenAIRE, ERIC, HAL, Zenodo), `commercial.py` (Semantic Scholar, CORE, NASA ADS/SciX, Scopus, Springer Nature, IEEE Xplore, Google Scholar, Web of Science), and `enrichers.py` (Unpaywall, OpenCitations).
     - `free_providers.py` and `keyed_providers.py` remain thin backwards-compatible re-export shims.
   - **Phase 1 (Parallel Keyword Search):** Queries up to 23 search providers concurrently via `asyncio.gather` and `httpx.AsyncClient`.
   - **Safe Degradation (`BaseProvider.safe_search`):**
     - `skipped_missing_key` when credentials are missing or global `SITAKA_TIER_MODE=free` is active.
     - `blocked` when a public endpoint enforces an HTML anti-bot gate (e.g., DBLP HTTP 202 Anubis), without bypassing or crashing.
   - **Phase 2A & 2B (Polymorphic `Phase2Enricher` DOI Enrichers):**
     - **Unpaywall (`/v2/<doi>`):** enriches `pdf_url` & `open_access` on Phase-1 results missing a PDF link (bounded by `enrichment_concurrency`).
     - **OpenCitations (`/index/v2/citation-count/doi:<doi>` & `/meta/v1/metadata/doi:<doi>`):** enriches `citations` on Phase-1 results (bounded by `enrichment_concurrency`) and supports direct DOI lookup when invoked explicitly.
4. **Normalization & Deduplication (`models.py`, `registry.deduplicate_papers`)**
   - Normalizes JSON/XML responses from all 25 providers into `PaperRecord` objects and deduplicates by **normalized DOI**, then **normalized title**.
5. **Exact DOI Verification, ID Resolution & Citations (`resolver.py`, `citations.py`)**
   - `verify_doi()` queries exact-match endpoints (`Crossref /works/{doi}`, `OpenAlex /works/https://doi.org/{doi}`, `DataCite /dois/{doi}`, `Unpaywall /v2/{doi}`, `OpenCitations`) concurrently, merges metadata non-destructively via `PaperRecord.merge_with`, runs a lightweight live `HEAD` probe (`_probe_pdf_url()`, `GET Range: bytes=0-0` fallback on HTTP `403`/`405`) on `oa_pdf_url`, tracks `retraction_source` provenance (`crossref+openalex` / `crossref` / `openalex_only` / `unavailable`), detects retraction/corrigendum notices and claim mismatches (`expected_title`/`expected_author`/`expected_year`), and emits a compact Metadata Integrity Card (`verbose=False` returns `sources_checked`; `verbose=True` returns full `provider_summary`).
   - `resolve_identifier()` auto-detects and resolves DOI, PMID, PMCID, and arXiv IDs with secondary DOI enrichment (calling `verify_doi(..., verbose=True)` for backwards compatibility).
   - `citations.py` deterministically formats APA 7th (`_capitalize_after_colon()`), Chicago 17th (`_chicago_headline_case()`, CMOS 17th §8.159), BibTeX (raw title in `{{...}}`), and RIS (`format_ris()`) without fabricating missing bibliographic fields.
6. **Zero-Dependency Async MCP Server (`mcp_server.py`, `mcp_prompts.py`, `sitaka-research mcp`)**
   - Concurrent `asyncio` JSON-RPC 2.0 stdio server supporting MCP `2025-06-18` (`2025-03-26`, `2024-11-05` fallback), stdout isolation, live `.env` reload on disk changes, `logging/setLevel`, `notifications/cancelled`, `_meta.progressToken` progress updates, and `completion/complete` autocomplete.
   - Exposes **11 model-visible tools** (`search_papers`, `verify_doi`, `resolve_identifier`, `format_citations`, `list_providers`, `doctor`, `supp_ai_lookup`, `journal_rank_lookup`, `shamela_search`, `shamela_open`, `open_setup_wizard`) with `annotations` & `outputSchema`, plus **8 app-only Setup Wizard tools** (`visibility: ["app"]`).
   - Exposes **4 read-only resources** (`sitaka://providers`, `sitaka://providers/{provider_id}`, `sitaka://config/status`, and `ui://sitaka/setup-wizard.html`) and **11 workflow prompts** (`mcp_prompts.py`, Sitaka Modes A–K).
7. **Companion Domain Modules (`supp_ai.py`, `journal_ranks.py`, `shamela.py`)**
   - **SUPP.AI (`sitaka-research supp-ai`):** Supplement-drug interactions powered by **SUPP.AI** (`https://supp.ai/api`, free keyless access, CC BY-NC 4.0 license) with a one-time local SQLite index when `SUPP_AI_DATA_DIR` points to an extracted `20211020_01` snapshot.
   - **Journal ranks (`journal_rank_lookup`):** Exact ISSN/title/acronym lookup in the official ABDC, CORE/ICORE, and FNEGE lists (minimum-row guard via `SITAKA_FNEGE_MIN_ENTRIES`, default `500`), downloaded on first use and cached for 30 days in `~/.cache/sitaka-research/`. Adds Scopus Serial Title metrics (`SCOPUS_API_KEY`, cached in `journal_ranks_scopus.json` for 30 days on hits / 7 days on misses, with explicit `quartile_source: "CiteScore"` and `sjr_quartile: null`; set `SITAKA_JOURNAL_RANK_CACHE=0` to bypass cache), user-supplied CSV lists from `~/.config/sitaka-research/journal_ranks/`, and the bundled SINTA list (`data/sinta.csv`), which a user file of the same name replaces.
   - **Maktabah al-Shamela (`sitaka-research shamela`):** Stateless async Streamable HTTP JSON-RPC client for the official **Maktabah Shamela Remote MCP** (`https://mcp.shamela.ws`, free keyless read-only access to 8,000+ classical Arabic & Islamic texts) with verified `https://shamela.ws/book/{book_id}/{page_id}` page links.

## 3. Search Execution Flow
1. `load_env()` loads `.env` from CWD / `~/.config/sitaka-research/.env` / repo root (and `mcp_server.py` reloads automatically when `.env` changes on disk).
2. `search_all(query, tier_mode)` executes Phase-1 providers concurrently and deduplicates results.
3. If `unpaywall` or `opencitations` are selected, Phase-2A & 2B run concurrently to enrich `pdf_url` and `citations`.
4. Returns deduplicated papers alongside per-provider status summaries (`ok`, `skipped_missing_key`, `blocked`, `error`).
