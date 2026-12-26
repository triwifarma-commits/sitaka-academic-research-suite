---
name: sitaka
description: >-
  Central Sitaka router and slash command (/sitaka) unifying all 25 scholarly
  providers, SUPP.AI biomedical interactions, Maktabah Shamela classical texts,
  10 MCP servers, 11 end-to-end academic modes (/sitaka-research, /sitaka-cite,
  /sitaka-doi, /sitaka-gap, /sitaka-write, /sitaka-polish, /sitaka-publish,
  /sitaka-word, /sitaka-audit, /sitaka-extract, /sitaka-mendeley),
  and GSD execution workflows under strict zero-hallucination integrity.
---

# /sitaka — Unified Sitaka Router (25 Providers + 10 MCPs + 11 Modes)

Central entry point for the **Sitaka** ecosystem. Classify the user's intent, dispatch to the single non-overlapping mode (A–K) or GSD workflow, and execute via Sitaka's unified 25-provider + 10-MCP backend.

## 1. Mode Dispatch Table (Zero Overlap)

| User Intent | Dispatch Target | Exclusive Scope & Output |
|---|---|---|
| Broad literature review, state-of-the-art survey, multi-paper synthesis | `/sitaka-research` | Mode A: 6-Section Master Report + 4-gate audit metrics |
| Ground a draft paragraph or claim with verified scholarly citations | `/sitaka-cite` | Mode B: Clean academic chat view (ready APA 7th prose + pure bibliography + handoff to `/sitaka-word`/`.bib`/`.ris`/`/sitaka-polish`) & full audit report (`./sitaka_output/cite/*.md`, Routing Plan, 6 variations, verbatim table, Funnel) |
| Verify a single DOI, URL, or explicit paper citation | `/sitaka-doi` | Mode C: Official Metadata Integrity Card (APA 7th + Chicago) |
| Map 3-axis research gaps or run internal 9-dimension substantive audit | `/sitaka-gap` | Mode D: 2-layer output (chat summary + `./sitaka_output/gap/*_gap.md` or `*_audit.md`) with zero-overlap handoffs |
| Draft a new IMRaD paper, justified research design, or essay from verified sources | `/sitaka-write` | Mode E: Modular orchestrator (mini-interview -> research/verify/gap D1/outline lock -> draft -> invokes `/sitaka-audit` + `/sitaka-polish`) |
| Polish EN/ID prose, remove AI-slop/calques, audit LLM edits, or run metrics | `/sitaka-polish` | Mode F: Clean human-voice rewrite + `sitaka_metrics.py` audit notes |
| Target SINTA/Scopus journals, run mock peer-review, blind/submit, or write rebuttal | `/sitaka-publish` | Mode G: 3-Gate (Target Lock -> Pre-Flight `manuscript_stats.py` & Mock Review -> Submission Pack) + `sitaka_publish_report.md` & `<journal_slug>/` |
| Compile multi-chapter Markdown and typeset `.docx` (10 presets, RTL Arabic, Open Tables, captions) | `/sitaka-word` | Mode H: Unified `.md` (0 orphan refs) + verified lossless `.docx` from `[^N]` notes |
| Audit a bibliography/manuscript for fabricated refs or fact-check claims against PDFs | `/sitaka-audit` | Mode I: Reference integrity table + full-text claim entailment report |
| Download full-text PDFs/supplements, decompose PDFs, search quotes, or curate datasets | `/sitaka-extract` | Mode J: Default `artikel_bersih.md`, `matriks_kutipan.md` on request, optional JSON/CSV/XLSX; `academic_helper.py` (`check`/`clean`/`find`) |
| Manage a Mendeley library, change citation style, or render `[@key]` markers with CSL (*Ibid./Op. cit.*, Cite-O-Matic) | `/sitaka-mendeley` | Mode K: `_Footnoted.md` (`[^N]`) for `/sitaka-word`, or `.docx` with live Mendeley Desktop fields |
| Plan, execute, verify, or debug a structured project/phase | Bundled GSD workflows | Atomic wave plan, empirical proof, clean state handoff |

### Workflow Dependency & Prerequisite Gate (`/sitaka-research`)

- **Tier 1 — Mandatory Upstream Prerequisite (`auto-run /sitaka-research` first when missing input):** `/sitaka-write` (no verified matrix/DOI), `/sitaka-gap` Sub-Mode D1 (no corpus/matrix), `/sitaka-extract` (no DOI/ID/local PDF). Stop and clarify only if the topic is ambiguous or conflicting.
- **Tier 2 — Conditional Fallback (trigger `/sitaka-research` only for gaps/replacements):** `/sitaka-cite`, `/sitaka-gap` Sub-Mode D2, `/sitaka-audit` (`NOT_FOUND`/`RETRACTED`), `/sitaka-publish` (reviewer requests).
- **Tier 3 — Independent (no `/sitaka-research` needed):** `/sitaka-doi`, `/sitaka-polish`, `/sitaka-word`, `/sitaka-mendeley`.

```mermaid
flowchart LR
    R["/sitaka-research (A)"]
    R -->|"Wajib (tanpa matriks)"| W["/sitaka-write (E)"]
    R -->|"Wajib (korpus D1)"| G1["/sitaka-gap D1 (D)"]
    R -->|"Wajib (tanpa DOI/PDF)"| X["/sitaka-extract (J)"]
    C["/sitaka-cite (B)"] -.->|"Fallback"| R
    G2["/sitaka-gap D2 (D)"] -.->|"Fallback"| R
    A["/sitaka-audit (I)"] -.->|"Ganti ref invalid"| R
    P["/sitaka-publish (G)"] -.->|"Permintaan reviewer"| R
    W --> AU["/sitaka-audit (I) + /sitaka-polish (F)<br/>auto post-write"] --> P --> EX["/sitaka-word (H)"]
    W -.->|"[@key] / gaya sitasi lain"| M["/sitaka-mendeley (K)"]
    P -.->|"Konversi gaya sitasi"| M
    M -->|"_Footnoted.md ([^N])"| EX
    A -.->|"Butuh PDF"| X
```

## 2. Unified Backend: 25 Providers, SUPP.AI, Shamela & 10 MCP Servers

- **Unified-First Priority:** Prefer `sitaka-mcp` (`search_papers`, `supp_ai_lookup`, `journal_rank_lookup`, `shamela_search`, `shamela_open`, `list_providers`, `doctor`) or CLI (`sitaka-research search "<query>" --json`, `sitaka-research supp-ai "<agent>" --with "<partner>" --json`, `sitaka-research shamela "<phrase>" --json`, `sitaka-research doctor`) for broad multi-provider discovery & DOI deduplication. Escalate to specialized MCPs for full-text PDF/LaTeX downloads, batch PMC XML, direct Shamela scoped reading (`shamela-mcp`), or native endpoints.
- **Canonical Domain Routing (`D00`–`D15` + `M01`–`M04`):** Whenever any mode executes provider discovery or lookup, inherit the Allowlist + Exclusion Guard matrix and `D00` Safe Fallback protocol from `/sitaka-research` (`skills/sitaka-research/SKILL.md`).
- **25 Providers & Companion Modules Covered:**
  - *Free / Polite / Public (18):* OpenAlex, Crossref, arXiv, Unpaywall, Europe PMC, DOAJ, DBLP, OpenAIRE, ERIC, HAL Open Science, Zenodo, bioRxiv/medRxiv, PubMed/NCBI, Semantic Scholar, DataCite, PLOS, PubMed Central (PMC OA), OpenCitations.
  - *Free Personal Key (3):* CORE, NASA ADS / SciX, Scopus (Elsevier).
  - *Freemium / Inst. / Paid (4):* Springer Nature, Google Scholar (SerpAPI), IEEE Xplore, Web of Science (Clarivate).
  - *Biomedical Companion:* **SUPP.AI** supplement-drug interaction evidence.
  - *Classical Heritage Companion:* **Maktabah al-Shamela** (8,000+ classical Arabic & Islamic texts via `shamela-mcp` / `sitaka-research shamela`).
- **10 MCP Servers Covered:** `sitaka-mcp`, `pubmed-mcp`, `arxiv-mcp-server`, `paper-search-mcp`, `serpapi-mcp`, `openalex-mcp`, `hal-mcp`, `scix-mcp`, `shamela-mcp`, `mendeley-mcp`.

## 3. Four Non-Negotiable Sitaka Invariants

1. **Zero Hallucination:** Never fabricate DOIs, PMIDs, authors, publication years, venues, journal metrics, abstracts, or in-text page numbers; flag `RETRACTED`, `BLOCKED`/`skipped_missing_key`, and `[NEEDS_LITERATURE: ...]` transparently.
2. **Planning Lock:** Clarify scope, domain boundaries, and deliverables before running broad searches or multi-file edits.
3. **Context Hygiene:** Keep tasks atomic; stay below ~50% context saturation; on 3 consecutive failures, dump state and reset cleanly.
4. **Empirical Validation:** Require observable evidence for every claim, citation, metric, or `.docx` export gate — never assume "it should work."

## 4. Ambiguous Request Protocol

If invoked without specifying a mode, infer from the payload: one DOI -> `/sitaka-doi`; draft citation patching -> `/sitaka-cite`; gap/internal audit -> `/sitaka-gap`; new IMRaD/essay drafting -> `/sitaka-write`; prose/AI-slop polish -> `/sitaka-polish`; journal/peer-review/rebuttal -> `/sitaka-publish`; `.md` compile/layout/DOCX export -> `/sitaka-word`; 2+ references or claim fact-check -> `/sitaka-audit`; PDF download/decomposition/dataset curation -> `/sitaka-extract`; Mendeley library, citation-style change, or `[@key]` rendering -> `/sitaka-mendeley`; broad topic -> `/sitaka-research`. If still ambiguous, ask **one** short clarifying question naming the recommended mode.
