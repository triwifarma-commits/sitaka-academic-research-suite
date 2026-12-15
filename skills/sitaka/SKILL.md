---
name: sitaka
description: >-
  Central Sitaka router and slash command (/sitaka) unifying all 25 scholarly
  providers, SUPP.AI biomedical interactions, Maktabah Shamela classical texts,
  9 MCP servers, 10 end-to-end academic modes (/sitaka-research, /sitaka-cite,
  /sitaka-doi, /sitaka-gap, /sitaka-write, /sitaka-polish, /sitaka-publish,
  /sitaka-export, /sitaka-audit, /sitaka-extract), and GSD execution workflows
  under strict zero-hallucination integrity.
---

# /sitaka — Unified Sitaka Router (25 Providers + 9 MCPs + 10 Modes)

Central entry point for the **Sitaka** ecosystem. Classify the user's intent, dispatch to the single non-overlapping mode (A–J) or GSD workflow, and execute via Sitaka's unified 25-provider + 9-MCP backend.

## 1. Mode Dispatch Table (Zero Overlap)

| User Intent | Dispatch Target | Exclusive Scope & Output |
|---|---|---|
| Broad literature review, state-of-the-art survey, multi-paper synthesis | `/sitaka-research` | Mode A: 6-Section Master Report + 4-gate audit metrics |
| Ground a draft paragraph or claim with verified scholarly citations | `/sitaka-cite` | Mode B: Paste-ready cited draft + 4-Section Citation Analysis |
| Verify a single DOI, URL, or explicit paper citation | `/sitaka-doi` | Mode C: Official Metadata Integrity Card (APA 7th + Chicago) |
| Map 3-axis research gaps or run internal 9-dimension substantive audit | `/sitaka-gap` | Mode D: State-of-the-Art + 3-Axis Gap Map or 9-Dimension Audit |
| Draft a new IMRaD paper, justified research design, or essay from verified sources | `/sitaka-write` | Mode E: Source-grounded IMRaD/essay draft + APA 7th bibliography |
| Polish EN/ID prose, remove AI-slop/calques, audit LLM edits, or run metrics | `/sitaka-polish` | Mode F: Clean human-voice rewrite + `sitaka_metrics.py` audit notes |
| Target SINTA/Scopus journals, run mock peer-review, blind/submit, or write rebuttal | `/sitaka-publish` | Mode G: Targeting table, mock review, submission pack, rebuttal matrix |
| Compile multi-chapter Markdown + APA 7th dedup and export 1-column A4 `.docx` | `/sitaka-export` | Mode H: Unified `.md` (0 orphan refs) + verified lossless `.docx` |
| Audit a bibliography/manuscript for fabricated refs or fact-check claims against PDFs | `/sitaka-audit` | Mode I: Reference integrity table + full-text claim entailment report |
| Download full-text PDFs/supplements, decompose PDFs, or curate structured datasets | `/sitaka-extract` | Mode J: Downloaded papers, `paper_manifest.json`, provenance-verified JSON/CSV/XLSX |
| Plan, execute, verify, or debug a structured project/phase | Bundled GSD workflows | Atomic wave plan, empirical proof, clean state handoff |

## 2. Unified Backend: 25 Providers, SUPP.AI, Shamela & 9 MCP Servers

- **Unified-First Priority:** Prefer `sitaka-mcp` (`search_papers`, `supp_ai_lookup`, `shamela_search`, `shamela_open`, `list_providers`, `doctor`) or CLI (`sitaka-research search "<query>" --json`, `sitaka-research supp-ai "<agent>" --with "<partner>" --json`, `sitaka-research shamela "<phrase>" --json`, `sitaka-research doctor`) for broad multi-provider discovery & DOI deduplication. Escalate to specialized MCPs for full-text PDF/LaTeX downloads, batch PMC XML, direct Shamela scoped reading (`shamela-mcp`), or native endpoints.
- **25 Providers & Companion Modules Covered:**
  - *Free / Polite / Public (18):* OpenAlex, Crossref, arXiv, Unpaywall, Europe PMC, DOAJ, DBLP, OpenAIRE, ERIC, HAL Open Science, Zenodo, bioRxiv/medRxiv, PubMed/NCBI, Semantic Scholar, DataCite, PLOS, PubMed Central (PMC OA), OpenCitations.
  - *Free Personal Key (3):* CORE, NASA ADS / SciX, Scopus (Elsevier).
  - *Freemium / Inst. / Paid (4):* Springer Nature, Google Scholar (SerpAPI), IEEE Xplore, Web of Science (Clarivate).
  - *Biomedical Companion:* **SUPP.AI** supplement-drug interaction evidence.
  - *Classical Heritage Companion:* **Maktabah al-Shamela** (8,000+ classical Arabic & Islamic texts via `shamela-mcp` / `sitaka-research shamela`).
- **9 MCP Servers Covered:** `sitaka-mcp`, `pubmed-mcp`, `arxiv-mcp-server`, `paper-search-mcp`, `serpapi-mcp`, `openalex-mcp`, `hal-mcp`, `scix-mcp`, `shamela-mcp`.

## 3. Four Non-Negotiable Sitaka Invariants

1. **Zero Hallucination:** Never fabricate DOIs, PMIDs, authors, publication years, venues, journal metrics, abstracts, or in-text page numbers; flag `RETRACTED`, `BLOCKED`/`skipped_missing_key`, and `[NEEDS_LITERATURE: ...]` transparently.
2. **Planning Lock:** Clarify scope, domain boundaries, and deliverables before running broad searches or multi-file edits.
3. **Context Hygiene:** Keep tasks atomic; stay below ~50% context saturation; on 3 consecutive failures, dump state and reset cleanly.
4. **Empirical Validation:** Require observable evidence for every claim, citation, metric, or `.docx` export gate — never assume "it should work."

## 4. Ambiguous Request Protocol

If invoked without specifying a mode, infer from the payload: DOI -> `/sitaka-doi`; draft citation patching -> `/sitaka-cite`; gap/internal audit -> `/sitaka-gap`; new IMRaD/essay drafting -> `/sitaka-write`; prose/AI-slop polish -> `/sitaka-polish`; journal/peer-review/rebuttal -> `/sitaka-publish`; `.md` compile/DOCX export -> `/sitaka-export`; bibliography audit/claim fact-check -> `/sitaka-audit`; PDF download/decomposition/dataset curation -> `/sitaka-extract`; broad topic -> `/sitaka-research`. If still ambiguous, ask **one** short clarifying question naming the recommended mode.
