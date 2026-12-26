---
name: sitaka-academic-research-suite
description: >-
  Unified Sitaka academic research, drafting, and publishing suite (25 scholarly
  providers, SUPP.AI biomedical interactions, Maktabah Shamela classical texts,
  10 MCP servers, 11 end-to-end modes from literature search, full-text
  extraction, and citation auditing to journal submission, DOCX export, and Mendeley/CSL citations) plus
  GSD workflow methodology for AI agents under strict zero-hallucination
  integrity.
---

# Sitaka — Unified Academic Research, Authoring & GSD Suite

Master manifest for AI agents operating **Sitaka**: **25 scholarly providers**, **SUPP.AI**, **Maktabah Shamela**, **10 MCP servers**, **11 non-overlapping academic modes (A–K)** across research, drafting, prose polish, peer-review publishing, lossless DOCX export, bibliography/claim auditing, full-text/dataset extraction, and Mendeley/CSL citation rendering, plus the bundled **Sitaka GSD** suite (`gsd/workflows/`, `gsd/skills/`, `gsd/agents/`).

## 1. Eleven Core Academic Modes & Slash Commands

Invoke the central router `/sitaka` ([skills/sitaka/SKILL.md](skills/sitaka/SKILL.md)) or jump directly to any specialized mode:

| Mode | Slash Command | Intent / Trigger Pattern | Required Deliverable |
|---|---|---|---|
| **A. Master Literature Research** | `/sitaka-research` ([SOP](skills/sitaka-research/SKILL.md)) | Broad topic, state-of-the-art survey, literature review | 6-Section Master Report (Executive Summary, Clusters, Relevance Table, Selected Abstracts, Verified Citations, Excluded Papers) |
| **B. Draft Citation Assistant** | `/sitaka-cite` ([SOP](skills/sitaka-cite/SKILL.md)) | Paragraph or claim needing grounded scholarly citations | Clean academic chat view (APA 7th prose + pure bibliography + handoff to `/sitaka-word`/`.bib`/`.ris`/`/sitaka-polish`) + full Layer 2 report (Routing Plan, 6 variations, verbatim table, Funnel) |
| **C. DOI Verification** | `/sitaka-doi` ([SOP](skills/sitaka-doi/SKILL.md)) | Single DOI, URL, or explicit paper lookup | Official Metadata Integrity Card (canonical DOI, authors, year, venue, OA PDF, verbatim abstract, APA 7th + Chicago) |
| **D. Academic Revision & Gap Analysis** | `/sitaka-gap` ([SOP](skills/sitaka-gap/SKILL.md)) | Literature gap mapping or internal manuscript audit | Two-layer output (chat summary + portable `.md`): 3-Axis Gap Map (D1, light-touch reuse) or 9-Dim Audit + drop-in revisions (D2, non-destructive) + zero-overlap handoffs |
| **E. Academic Drafting & Research Design** | `/sitaka-write` ([SOP](skills/sitaka-write/SKILL.md)) | Modular drafting orchestrator (mini-interview -> research/verify/gap D1/outline lock -> IMRaD or essay) | Source-grounded draft + invoked `/sitaka-audit` & `/sitaka-polish` + 1:1 APA 7th bibliography |
| **F. Bilingual Prose Polish & Anti-AI-Slop** | `/sitaka-polish` ([SOP](skills/sitaka-polish/SKILL.md)) | Polish EN/ID prose (`.md`, `.docx`, or text), remove AI-slop/calques, auto-preset | Non-destructive `*-polished.<ext>` (XML-safe `.docx` via `docx_sync.py`) + 4-block `sitaka_metrics.py` report |
| **G. Journal Publishing & Peer-Review** | `/sitaka-publish` ([SOP](skills/sitaka-publish/SKILL.md)) | 3-gate: Target Lock -> Compliance, Pre-Flight Hygiene (`manuscript_stats.py`) & Mock Review -> Submission Pack (+ optional rebuttal) | `sitaka_publish_report.md`, `<journal_slug>/` pack, guideline control table, mock review, rebuttal matrix |
| **H. Compilation & Lossless DOCX Export** | `/sitaka-word` ([SOP](skills/sitaka-word/SKILL.md)) | Merge multi-chapter MD, native `word/footnotes.xml`, 10 academic/book/RTL presets, `--blind` scrub | Unified `.md` (0 orphan refs/notes) + verified 1-col A4 `.docx` via `sitaka_word.py` |
| **I. Bibliography Audit & Claim Fact-Check** | `/sitaka-audit` ([SOP](skills/sitaka-audit/SKILL.md)) | PDF/MD/DOCX (`docx_to_markdown.py`, EN/ID headings), Parallel DOI Sweep (`verify_doi`), Shamela `M02`, claim check on PDFs from `/sitaka-extract`, 1-DOI fast-path -> `/sitaka-doi` | 2-layer output (concise chat + `audit_report.md` & validated JSON; optional viewer) |
| **J. Full-Text & Dataset Extraction** | `/sitaka-extract` ([SOP](skills/sitaka-extract/SKILL.md)) | Download PDFs/supplements (`--input_json_path`), decompose PDFs, detect previews/scans, search cross-line quotes (`academic_helper.py`) | Default `artikel_bersih.md`, `matriks_kutipan.md` on request, optional provenance-verified JSON/CSV/XLSX dataset |
| **K. Mendeley & CSL Citations** | `/sitaka-mendeley` ([SOP](skills/sitaka-mendeley/SKILL.md)) | Manage Mendeley library (`mendeley-mcp`), change citation styles, render `[@key]` markers with CSL (*Ibid./Op. cit.*, `.bib`/`.ris`/CSL-JSON, Cite-O-Matic) | `_Footnoted.md` (`[^N]`) for `/sitaka-word`, or `.docx` with live Mendeley Desktop fields |

## 2. Unified Engine: 25 Providers, SUPP.AI, Shamela & 10 MCP Servers

### Tool-Selection Priority (Unified-First)
1. **Default broad discovery & DOI dedup:** Call `sitaka-mcp` (`search_papers`, `supp_ai_lookup`, `journal_rank_lookup`, `shamela_search`, `shamela_open`, `list_providers`, `doctor`) if connected, or fall back to CLI (`sitaka-research search "<query>" --json`, `sitaka-research supp-ai "<agent>" --with "<partner>" --json`, `sitaka-research shamela "<phrase>" --json`, `sitaka-research doctor`).
2. **Deep provider-specific actions:** Use the specialized MCP server when you need full-text PDF/LaTeX downloads, batch PMC XML, native provider endpoints, or direct Shamela scoped/multi-page reading (`shamela-mcp`).

### All 25 Academic Providers + Companion Modules
- **Tier 1 — Free / Polite / Public (18):** OpenAlex, Crossref, arXiv, Unpaywall *(Phase-2 OA PDF enricher)*, Europe PMC, DOAJ, DBLP, OpenAIRE, ERIC, HAL Open Science, Zenodo, bioRxiv / medRxiv, PubMed / NCBI, Semantic Scholar *(public pool / key)*, DataCite, PLOS, PubMed Central (PMC OA), OpenCitations *(Phase-2 citation enricher)*.
- **Tier 2 — Free Personal Key (3):** CORE, NASA ADS / SciX, Scopus (Elsevier Free Dev).
- **Tier 3 — Freemium / Inst. / Paid (4):** Springer Nature, Google Scholar (SerpAPI), IEEE Xplore *(inst. email)*, Web of Science (Clarivate).
- **Biomedical Companion Module:** **SUPP.AI** (`sitaka-research supp-ai` / `supp_ai_lookup`) for supplement-drug interactions with clinical/human/animal & `RETRACTED` evidence flags.
- **Classical Heritage Companion Module:** **Maktabah al-Shamela** (`sitaka-research shamela` / `shamela_search`, `shamela_open`, or `shamela-mcp`) for 8,000+ classical Arabic & Islamic texts with verified `shamela.ws/book/{book_id}/{page_id}` page links.

### All 10 Bundled MCP Servers (`mcp/`)
1. `sitaka-mcp` ([sitaka-mcp.json](mcp/sitaka-mcp.json)) — Built-in zero-dependency stdio server exposing all **25 providers + SUPP.AI + Shamela**.
2. `pubmed-mcp` ([pubmed-mcp.json](mcp/pubmed-mcp.json)) — PubMed & PMC OA search, summaries, and batch article downloads.
3. `arxiv-mcp-server` ([arxiv-mcp.json](mcp/arxiv-mcp.json)) — arXiv search, PDF/LaTeX downloads, outlines, and section reading.
4. `paper-search-mcp` ([paper-search-mcp.json](mcp/paper-search-mcp.json)) — Multi-source academic search & PDF fallback.
5. `serpapi-mcp` ([serpapi-mcp.json](mcp/serpapi-mcp.json)) — Google Scholar via SerpAPI.
6. `openalex-mcp` ([openalex-mcp.json](mcp/openalex-mcp.json)) — Official OpenAlex MCP.
7. `hal-mcp` ([hal-mcp.json](mcp/hal-mcp.json)) — Official CCSD HAL Open Science MCP.
8. `scix-mcp` ([scix-mcp.json](mcp/scix-mcp.json)) — Official NASA ADS / SciX MCP.
9. `shamela-mcp` ([shamela-mcp.json](mcp/shamela-mcp.json)) — Official Maktabah Shamela Remote MCP (8,000+ classical Arabic & Islamic books, free, no auth).
10. `mendeley-mcp` ([mendeley-mcp.json](mcp/mendeley-mcp.json)) — Personal Mendeley library (isolated venv, separate OAuth login).

## 3. Research Pipeline, 4 Quality Gates & Zero-Hallucination

1. **Query, Anti-Noise Guards & Domain Routing (`D00`–`D15` + `M01`–`M04`):** Apply `USER QUERY != SEARCH QUERY` (cross-language synonyms), Faceted Multi-Query Decomposition (split cross-disciplinary/classical+modern queries), Domain Isolation & Polysemy Guard, Author-Year & Primary Source Priority, and Sentence Boundary Guard. Route each facet via the canonical 15-domain + `D00` Safe Fallback + 4-modifier Allowlist/Exclusion Guard table in [sitaka-research/SKILL.md](skills/sitaka-research/SKILL.md).
2. **3-Layer Dedup & 4 Quality Gates:** Deduplicate via `Canonical DOI -> Normalized Title -> Fuzzy + Year`, then screen through **Gate 1 — Domain Gate**, **Gate 2 — Metadata Gate**, **Gate 3 — Relevance Gate** (`Direct 0.85–1.00`, `Contextual 0.70–0.84`, `Theoretical 0.50–0.69`), and **Gate 4 — Evidence Gate**. Classify as `VERIFIED`, `PARTIAL`, or `EXCLUDED`.
3. **3-Axis Research Gap Framework:** Map **Epistemological Gap**, **Ontological Gap**, and **Axiological Gap**.
4. **Zero-Hallucination & Page Verification Tiering:** Never fabricate DOIs, PMIDs, authors, years, venues, journal metrics, abstracts, or in-text pages. Apply strict **Page Verification Tiering** (*Specific Pages Verified* from readable OA PDF / *Article Range Only* / *Unavailable*), surface `RETRACTED`, `BLOCKED`/`skipped_missing_key`, and `[NEEDS_LITERATURE: ...]` transparently, and append sequentially to multi-chapter matrices without overwriting verified entries.

## 4. Sitaka GSD Execution Suite

Apply Sitaka's 4 Core Rules: **Planning Lock**, **State Persistence**, **Context Hygiene** (~2–3 atomic tasks/plan, <50% context, 3-strike reset), and **Empirical Validation**.

| User Intent | Primary Workflow | Supporting Skill / Agent |
|---|---|---|
| Research a phase or topic | [gsd/workflows/research-phase.md](gsd/workflows/research-phase.md) | [gsd/agents/gsd-researcher.md](gsd/agents/gsd-researcher.md) |
| Initialize or plan a project | [gsd/workflows/new-project.md](gsd/workflows/new-project.md), [gsd/workflows/plan.md](gsd/workflows/plan.md) | [gsd/skills/planner/SKILL.md](gsd/skills/planner/SKILL.md), [gsd/skills/plan-checker/SKILL.md](gsd/skills/plan-checker/SKILL.md) |
| Execute planned waves / sprint | [gsd/workflows/execute.md](gsd/workflows/execute.md), [gsd/workflows/sprint.md](gsd/workflows/sprint.md) | [gsd/skills/executor/SKILL.md](gsd/skills/executor/SKILL.md), [gsd/agents/gsd-executor.md](gsd/agents/gsd-executor.md) |
| Verify outputs empirically | [gsd/workflows/verify.md](gsd/workflows/verify.md) | [gsd/skills/verifier/SKILL.md](gsd/skills/verifier/SKILL.md), [gsd/skills/empirical-validation/SKILL.md](gsd/skills/empirical-validation/SKILL.md) |
| Debug systematically (3-strike) | [gsd/workflows/debug.md](gsd/workflows/debug.md) | [gsd/skills/debugger/SKILL.md](gsd/skills/debugger/SKILL.md), [gsd/agents/gsd-debugger.md](gsd/agents/gsd-debugger.md) |
| Map an unfamiliar codebase | [gsd/workflows/map.md](gsd/workflows/map.md) | [gsd/skills/codebase-mapper/SKILL.md](gsd/skills/codebase-mapper/SKILL.md) |
| Manage context & token budget | [gsd/skills/token-budget/SKILL.md](gsd/skills/token-budget/SKILL.md) | [gsd/skills/context-compressor/SKILL.md](gsd/skills/context-compressor/SKILL.md), [gsd/skills/context-health-monitor/SKILL.md](gsd/skills/context-health-monitor/SKILL.md) |

> Full docs & setup: [README.md](README.md) · [docs/SKILLS_GUIDE.md](docs/SKILLS_GUIDE.md) · [docs/PROVIDERS.md](docs/PROVIDERS.md) · [docs/API_KEYS_GUIDE.md](docs/API_KEYS_GUIDE.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [mcp/README.md](mcp/README.md) · [gsd/README.md](gsd/README.md) · [gsd/workflows/help.md](gsd/workflows/help.md)
