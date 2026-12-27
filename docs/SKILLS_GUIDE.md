# Sitaka Skills Usage Guide

Practical user guide for running **Sitaka Academic Research Suite** across its central router (`/sitaka`) and **11 non-overlapping academic modes (A–K)**.

For installation, API keys, and architecture details, see [README.md](../README.md), [API_KEYS_GUIDE.md](API_KEYS_GUIDE.md), [PROVIDERS.md](PROVIDERS.md), and [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Quick Start: Central Router (`/sitaka`) vs. Direct Mode

- **Unsure which mode fits?** Start with **`/sitaka <your request>`**. The router inspects your input and dispatches it to the single matching mode (A–K).
- **Already know the task?** Call the mode directly (for example, `/sitaka-research ...`, `/sitaka-doi ...`, or `/sitaka-polish ...`).

---

## 2. End-to-End Workflow & Prerequisite Gate

`/sitaka-research` (Mode A) is the **upstream discovery engine**. Modes fall into three dependency tiers:

- **Tier 1 — Mandatory Prerequisite (`auto-run /sitaka-research` first when missing input):**
  - `/sitaka-write` (Mode E) when no verified matrix or source DOI is supplied *(preceded by Stage 0 mini-interview to lock topic/angle, mode, language, and outline)*.
  - `/sitaka-gap` **Sub-Mode D1** when only a raw topic is supplied (no paper set/matrix).
  - `/sitaka-extract` (Mode J) when no DOIs, arXiv IDs, PMIDs, PMCIDs, or local PDFs are supplied.
- **Tier 2 — Conditional Fallback (calls `/sitaka-research` only for missing/invalid sources):**
  - `/sitaka-cite` (Mode B), `/sitaka-gap` **Sub-Mode D2**, `/sitaka-audit` (Mode I, to replace `NOT_FOUND` or `RETRACTED` entries), `/sitaka-publish` (Mode G, for reviewer literature requests).
- **Tier 3 — Independent (runs directly without `/sitaka-research`):**
  - `/sitaka-doi` (Mode C), `/sitaka-polish` (Mode F), `/sitaka-word` (Mode H), `/sitaka-mendeley` (Mode K).

```mermaid
flowchart LR
    R["/sitaka-research (Mode A)\nD00-D15 + M01-M04"]
    R -->|"Mandatory (no matrix)"| W["/sitaka-write (E)"]
    R -->|"Mandatory (D1 corpus)"| G1["/sitaka-gap D1 (D)"]
    R -->|"Mandatory (no DOI/PDF)"| X["/sitaka-extract (J)"]
    C["/sitaka-cite (B)"] -.->|"Fallback [NEEDS_LITERATURE]"| R
    G2["/sitaka-gap D2 (D)"] -.->|"Fallback [NEEDS_LITERATURE]"| R
    A["/sitaka-audit (I)"] -.->|"Replace invalid refs"| R
    P["/sitaka-publish (G)"] -.->|"Reviewer requests"| R
    D["/sitaka-doi (C)"] --> W
    W --> AU["/sitaka-audit lite + /sitaka-polish (F)\nauto post-write"] --> P --> EX["/sitaka-word (H)"]
    W -.->|"[@key] / other CSL styles"| M["/sitaka-mendeley (K)"]
```

---

## 3. Mode-by-Mode Guide (A–K)

| Mode | Command | Best For | Required Input | Default Output (`CWD`-relative) |
|---|---|---|---|---|
| **A** | `/sitaka-research` | Broad literature review, multi-paper synthesis | Topic or research question | `./sitaka_output/research/YYYY-MM-DD_<slug>.md` *(6-Section Report)* |
| **B** | `/sitaka-cite` | Grounding claims inside an existing paragraph | Draft paragraph/claims | `./sitaka_output/cite/YYYY-MM-DD_<slug>.md` *(Layer 2: 6 Variations, Verbatim Table, Routing Plan, Funnel, optional `.bib`/`.ris`)* |
| **C** | `/sitaka-doi` | Checking one DOI, URL, or explicit citation | Single DOI / URL / citation | `./sitaka_output/doi/YYYY-MM-DD_<slug>.md` *(Metadata Integrity Card)* |
| **D** | `/sitaka-gap` | 3-Axis gap map (D1) or 9-dim draft audit (D2) | Topic/matrix (D1) or draft (D2) | `./sitaka_output/gap/YYYY-MM-DD_<slug>_gap.md` *(D1)* / `*_audit.md` *(D2)* |
| **E** | `/sitaka-write` | Modular drafting orchestrator (IMRaD, design, or essay) | Topic, verified matrix/DOI, or refs (Stage 0 mini-interview locks outline) | `./sitaka_output/drafts/YYYY-MM-DD_<slug>.md` *(auto lite-audit + polish)* |
| **F** | `/sitaka-polish` | EN/ID prose polish & anti-AI-slop audit (auto-preset, XML-safe `.docx` sync) | Draft text, `.md`, `.docx`, or `.md + .docx` | Non-destructive `*-polished.<ext>` beside source + 4-block metrics/audit report |
| **G** | `/sitaka-publish` | 3-gate: Target Lock → Pre-Flight Hygiene (`manuscript_stats.py`) & Mock Review → Submission Pack (+ optional rebuttal) | Near-final manuscript (+ reviews) | `sitaka_publish_report.md` + `<manuscript_dir>/<journal_slug>/` (`*_blinded.md/.docx`, `submission_pack.md`) |
| **H** | `/sitaka-word` | Multi-chapter merge, native `word/footnotes.xml`, 10 presets (incl. RTL Arabic), `--blind` scrub | Markdown manuscript / chapters | `./sitaka_output/export/YYYY-MM-DD_<slug>.docx` + `.md` *(post-export gate)* |
| **I** | `/sitaka-audit` | Bulk bibliography & PDF/DOCX claim fact-checking (EN/ID headings, Parallel DOI Sweep, Shamela `M02`, 1-DOI fast-path → `/sitaka-doi`) | Reference list, manuscript PDF/MD/DOCX, or 1 DOI | 2-layer output: chat summary + `./sitaka_output/audit/YYYY-MM-DD_<slug>.md` + `.json` |
| **J** | `/sitaka-extract` | Full-text PDF/XML download (`--input_json_path`), preview/scan check, clean MD & quote lookup (`academic_helper.py`) | DOIs/IDs/PDFs, `daftar-pustaka.md`, or clear topic | Default `artikel_bersih.md`, `matriks_kutipan.md` on request, optional JSON/CSV/XLSX under `./sitaka_output/extract/<slug>/` |
| **K** | `/sitaka-mendeley` | Mendeley library (`mendeley-mcp`) & CSL rendering of `[@key]` markers | Markdown/`.docx` draft + `.bib`/`.ris`/CSL-JSON | `_Footnoted.md` for `/sitaka-word`, or `.docx` with Cite-O-Matic fields |

### Example Prompts (Copy-Paste Ready)

- **Mode A (`/sitaka-research`):**
  `/sitaka-research digital reading formats and reading comprehension among university students`
- **Mode B (`/sitaka-cite`):**
  `/sitaka-cite "Students who read long academic texts in print tend to show stronger reading comprehension than those reading on screens."`
- **Mode C (`/sitaka-doi`):**
  `/sitaka-doi 10.1186/1744-9081-6-24`
- **Mode D (`/sitaka-gap`):**
  - *D1 (Gap Map):* `/sitaka-gap ./sitaka_output/research/2026-12-21_digital-reading.md`
  - *D2 (Draft Audit):* `/sitaka-gap audit and revise ./sitaka_output/drafts/2026-12-21_digital-reading.md`
- **Mode E (`/sitaka-write`):**
  - *From verified matrix:* `/sitaka-write draft an IMRaD literature review from ./sitaka_output/research/2026-12-21_digital-reading.md`
  - *Topic only (triggers Stage 0 mini-interview + research + Gap D1 + Outline Lock):* `/sitaka-write --preset akademik legal framework of asteroid mining`
  - *References only (triggers focus-angle & outline mini-interview):* `/sitaka-write propose 2–3 angles and draft an essay from ./sitaka_output/research/matrix.csv`
  - *Comparative study (activates Dual-Table structure):* `/sitaka-write --preset akademik compare international space law and Islamic mining fiqh`
- **Mode F (`/sitaka-polish`):**
  - *Markdown (auto-preset or explicit):* `/sitaka-polish ./sitaka_output/drafts/2026-12-21_digital-reading.md --preset akademik`
  - *Paired `.md` + `.docx` (syncs body via `scripts/docx_sync.py`):* `/sitaka-polish manuscript_B5.docx manuscript.md`
- **Mode G (`/sitaka-publish`):**
  `/sitaka-publish ./manuscript.md` *(Gate 1 locks target journal & official guidelines → Gate 2 runs `manuscript_stats.py` + mock review → Gate 3 builds `<journal_slug>/` submission pack)*
- **Mode H (`/sitaka-word`):**
  `/sitaka-word ./sitaka_output/drafts/2026-12-21_digital-reading.md`
- **Mode I (`/sitaka-audit`):**
  `/sitaka-audit ./my_paper/manuscript.pdf` *(or `.docx` — supports `Daftar Pustaka` & `footnotes.xml`; a single DOI auto-routes to `/sitaka-doi`)*
- **Mode J (`/sitaka-extract`):**
  - *Download & clean copy (default `artikel_bersih.md`):* `/sitaka-extract download and convert 10.1111/ejed.12533 to artikel_bersih.md` *(uses `--input_json_path`, runs `academic_helper.py check` + `clean`)*
  - *Cross-line quote lookup:* `/sitaka-extract find "practice of freedom" in ./sitaka_output/extract/`
  - *Optional structured dataset:* `/sitaka-extract extract sample size, imaging modality, and key findings from 10.1371/journal.pbio.3002031, 10.1111/adb.13264`
- **Mode K (`/sitaka-mendeley`):**
  `/sitaka-mendeley render draft_CiteKey.md with library.bib as Indonesian Chicago footnotes`

---

## 4. Domain Routing Quick-Reference (`D00`–`D15` + `M01`–`M04`)

Sitaka does **not** broadcast raw queries blindly to all 25 providers. `/sitaka-research` prints a **Pre-Search Routing Plan** in chat before calling `search_papers`, while `/sitaka-cite` executes the same `D00`–`D15` + `M01`–`M04` allowlist routing **internally** and archives the Routing Plan table inside its Layer 2 report so chat stays clean:

`Facet | Domain Code | Modifier | Query (adapted) | Providers Allowlist | Excluded | MCP`

- **Core Backbone (always active):** `openalex`, `crossref`, `semantic_scholar`, `google_scholar` (+ Phase-2 enrichers `unpaywall` for OA PDFs and `opencitations` for citation counts). `/sitaka-cite` searches `openalex` alone first, falls back to specialist providers or `crossref`, and runs `verify_doi` on every cited DOI.
- **15 Canonical Domains (`D01`–`D15`):**
  - Humanities & Heritage: `D01` Philosophy/Ethics, `D02` Humanities/History/Literature, `D03` Islamic Studies & Classical Arabic, `D04` Linguistics & Translation.
  - Law, Business & Social: `D05` Law/Governance/Policy, `D06` Economics/Business/Finance, `D07` Social Sciences/Media/Culture, `D08` Psychology/Behavioral Science/Education.
  - Health & Bio: `D09` Biomedical/Clinical/Neuroscience, `D10` Public Health/Epidemiology, `D11` Life Sciences/Agriculture/Ecology, `D12` Earth/Environment/Sustainability.
  - STEM & Design: `D13` Physics/Chemistry/Math/Space, `D14` CS/AI/Data/Engineering/HCI, `D15` Architecture/Urban/Design/Media Arts.
- **Multidisciplinary topics:** split into **1 facet per domain** (`[Domain A] + [Domain B] + [Modifier]`), so Philosophy (`D01`) never pulls `pubmed` noise and Neuroscience (`D09`) never pulls `nasa_ads` noise.
- **`D00` Safe Fallback:** if a query does not clearly fit `D01`–`D15`, Pass-1 queries **Core Backbone + general OA repos** (`openaire`, `zenodo`, `doaj`, `core`) while excluding niche specialists, then auto-reclassifies from the top 10–15 results for Pass-2 (`D00 -> Dxx`).
- **4 Query Type Modifiers (`M01`–`M04`):**
  - `M01` **`REGIONAL_ID`:** Indonesian/local phrasing sent only to multidisciplinary providers (`google_scholar`, `openalex`, `crossref`, `zenodo`, `doaj`).
  - `M02` **`CLASSICAL_ARABIC`:** Arabic/Islamic heritage or English queries referencing classical Arabic books → suggests/routes to `shamela-mcp`.
  - `M03` **`SUPP_INTERACTION`:** Supplement/drug/herbal interactions → adds `sitaka-mcp` (`supp_ai_lookup`).
  - `M04` **`DATASET_DOI`:** Dataset/software/DOI resolution → enables `datacite`, `zenodo`, `openaire` + `resolve_identifier`/`verify_doi`.

Full provider allowlists and exclusion guards live in [skills/sitaka-research/SKILL.md](../skills/sitaka-research/SKILL.md).

---

## 5. Output Paths & Workspace Overrides

- All generated artifacts are saved relative to your **active workspace / current working directory** under `./sitaka_output/<mode>/YYYY-MM-DD_<slug>.<ext>` (never inside the skill installation directory or OS `Downloads/`).
- To customize output locations for a private project, define custom paths in your workspace `AGENTS.md`. Sitaka respects workspace overrides automatically.
- For `/sitaka-research`, the **full 6-section report** (including all `VERIFIED` verbatim abstracts inside collapsible `<details>` blocks) is written to disk, while the **chat reply** stays concise with the Routing Plan, core synthesis, audit metrics, and **Handoff & Next Steps**.

### Mode B (`/sitaka-cite`): Academic Reading View & Layer 2 Report

- **Layer 1 (Chat — Zero Technical Logs):** Built for comfortable academic reading and direct copy-paste to Word. Displays only a 1-line summary, **Option 1** ready-to-paste APA 7th prose, a **pure APA 7th reference list** (no quartile or `[Klasik Otoritatif]` tags), optional 1–2 line accuracy notes (`[UNVERIFIED_QUOTE]`, `CLAIM TOO STRONG`, attribution corrections, or `[NEEDS_LITERATURE: ...]`), and a 4-item **Next Steps** menu:
  1. Export to Word (`.docx`) with `/sitaka-word`
  2. Choose another variation (**Options 2–6**) from the full report
  3. Export standalone `.bib` / `.ris` / `.txt` files for Zotero/Mendeley
  4. Polish prose into a final draft with `/sitaka-polish`
- **Layer 2 (`./sitaka_output/cite/YYYY-MM-DD_<slug>.md`):** Full audit archive with reproducibility header (`Mode`, `Timestamp`, 8-char `Hash Draf`), **§1** atomic claims (7 types including `DIRECT_QUOTE`), **§2** 6 substantively distinct paragraph variations (*Primary Classic & Direct*, *Multi-Source Convergent*, *Evidence-First*, *Critical Hedging*, *Contemporary & Empirical*, *Original-Preserving*), **§3** verbatim ground-truth evidence table, **§4** `Pre-Search Routing Plan`, provider status, reconciliation funnel, and collapsible `<details>` **`.bib` / `.ris`** export blocks.
- **Prestige Firewall:** Quartiles and `[Klasik Otoritatif]` tags never appear inside chat bibliographies or core APA 7th strings. Inside Layer 2, quartiles are CiteScore quartiles from `journal_rank_lookup`, labeled with year and subject; missing quartile metadata is labeled `[Q: N/A]` (never guessed as `Non-Q`).

### Mode D (`/sitaka-gap`): Two-Layer Output, Light-Touch Reuse & Non-Destructive Audit

- **Layer 1 (Chat — Concise):** Presents the verdict, core gap/score summary table, a clickable link to the saved Markdown report, and tailored **Next-Step Handoffs** — never dumping full multi-page reports into chat.
- **Layer 2 — Sub-Mode D1 (`./sitaka_output/gap/YYYY-MM-DD_<slug>_gap.md`):**
  - **Light-Touch Matrix Reuse Guard:** If a verified literature matrix already exists (e.g. `./sitaka_output/research/*.md`), D1 reads metadata and abstracts directly without deeply re-verifying papers; missing fields are fetched lightly or recorded as `unavailable in metadata`.
  - Contains all 5 deliverables: State-of-the-Art comparative matrix, paper profiles with **verbatim abstracts & dual citations (APA 7th + Chicago 17th)**, 3-Axis Gaps (*Epistemological*, *Ontological*, *Axiological*), State-of-the-Art vs. Manuscript Contribution matrix, and 2–4 Research Questions.
- **Layer 2 — Sub-Mode D2 (`./sitaka_output/gap/YYYY-MM-DD_<slug>_audit.md`):**
  - **Quick Deterministic Check (Run First):** Checks body word count (vs. 6,000–8,000 journal limit), orphan bibliography entries, missing in-text citations, single-source dependency (top cited frequencies), and metadata anomalies already noted in the companion matrix.
  - **Non-Destructive Default:** Outputs the 9-dimension audit report, reference verification matrix with `[NEEDS_LITERATURE: ...]` flags, **drop-in revision blocks** (preserving author voice), and Changelog/Author Queries — never overwriting original manuscripts unless explicitly requested.
- **Zero-Overlap Handoff Map:**

| Need | Target Skill | When to Suggest |
|---|---|---|
| Harvest corpus / close `[NEEDS_LITERATURE: ...]` | `/sitaka-research` | D1 lacks a matrix; D2 flags missing primary sources |
| Spot-check 1 DOI / metadata / retraction | `/sitaka-doi` | Suspicious DOI, year, edition, or page mismatch |
| Full PDF/DOCX bibliography & claim entailment audit | `/sitaka-audit` | Deep verification (Parallel DOI Sweep, Shamela `M02`, full-text PDFs) |
| Draft IMRaD manuscript from gap map & RQs | `/sitaka-write` | After author approves the D1 gap report |
| EN/ID prose polish, anti-AI-slop & calques | `/sitaka-polish` | After D2 substantive revisions are applied |
| Venue targeting, mock double-blind review, rebuttal | `/sitaka-publish` | Manuscript ready for pre-submission stress test |
| Lossless 1-column A4 `.docx` export (0 orphans) | `/sitaka-word` | Final build after revision and polish |

### Mode E (`/sitaka-write`): Modular Pipeline Orchestrator & Mini-Interview

`/sitaka-write` acts as a lean **modular orchestrator** with zero overlap across sibling skills (full Mermaid diagram and templates live in [skills/sitaka-write/references/pipeline_orchestration.md](../skills/sitaka-write/references/pipeline_orchestration.md)):

- **Stage 0 — Intake Contract & Mini-Interview (`ask_question`):** Before researching or drafting, locks 3 mandatory elements: **(1)** Topic / Focus Angle, **(2)** Mode (`--preset akademik` IMRaD vs. `--preset semiformal` Reflective Essay) + Language (`ID`/`EN`), and **(3)** Confirmed Outline. If given *references only* or *topic only*, `/sitaka-write` asks one focused question at a time with a `(Recommended)` option.
- **Stage 1 — Two-Tiered Pre-Writing Pipeline** *(skips steps already completed in supplied inputs)*:
  - *Journal IMRaD Track (`--preset akademik`):* `/sitaka-research` → `verify_doi` / `/sitaka-audit` (+ `/sitaka-extract` OA PDFs when page quotes are needed) → `/sitaka-gap` (D1) → **Outline Lock**.
  - *Reflective Essay Track (`--preset semiformal`):* `/sitaka-research` → `verify_doi` → **Outline Lock** *(Gap D1 & Extract optional)*.
- **Stage 2 — Core Drafting Rules:** IMRaD spine (`Why? -> How? -> What? -> So What`) and justified research design (Academic Mode), flexible narrative flow (Essay Mode), `[NEEDS_LITERATURE: ...]` fallback, Dual-Table Comparative Standard for 2+ entities, and 1:1 APA 7th parity (including classical Arabic works via `shamela.ws`).
- **Stage 3 — Automatic Post-Draft Quality Gate:** Automatically checks 1:1 citation parity (`0` orphans), then invokes **`/sitaka-audit`** for new or doubtful DOIs and **`/sitaka-polish`** with the locked preset.
- **Stage 4 — Optional Handoffs:** `/sitaka-cite` (close `[NEEDS_LITERATURE]` markers), `/sitaka-gap` (D2), `/sitaka-publish`, and `/sitaka-word`.

### Mode G (`/sitaka-publish`): 3-Gate Lifecycle & Per-Venue Packaging

- **Gate 1 — Target & Guideline Lock (Hard Stop):** Halts before revising or packaging until a target journal (SINTA/OJS or Scopus/WoS) and its official Author Guidelines / template are locked. Verifies active ISSN status and OA model (`Diamond OA` vs. `Hybrid` / `Gold OA` / `Toll-Access`), and looks up ABDC, CORE/ICORE, FNEGE, and bundled SINTA (`local_sinta`) ranks plus Scopus SJR/CiteScore with `journal_rank_lookup`. WoS is not covered; confirm the final SINTA target (or any `not_found`) on the SINTA portal.
- **Gate 2 — Compliance, Pre-Flight Hygiene & Mock Review:** Runs stdlib `scripts/manuscript_stats.py` for dual word/character counts, `[^N]` footnote parity, prose em/en dashes, reference recency & heuristic flags, and blinding leaks, followed by mock desk-reject and double-blind peer review (`references/peer_review_rubric.md`).
- **Gate 3 — Venue-Specific Submission Pack (+ Optional Rebuttal):** Places the living report at `sitaka_publish_report.md` and builds a sibling submission folder `<manuscript_dir>/<journal_slug>/` (`*_blinded.md/.docx`, optional named copy, `submission_pack.md`, and required official forms) — intentionally adjacent to the manuscript rather than under `./sitaka_output/`.

### Mode H (`/sitaka-word`): Unified Compilation & Native Footnotes

- Compiles single or multi-chapter Markdown with zero orphan references or notes, converting `[^N]` markers into native `word/footnotes.xml`.
- Ships **10 academic/book/Arabic-RTL presets** (native `Heading 1–3`, Auto-BiDi/RTL, 3-rule Open Tables, `SEQ` captions, Roman/Arabic paging), optional `--blind` metadata scrubbing, and a mandatory post-export verification gate.

### Mode I (`/sitaka-audit`): 2-Layer Integrity Audit & Fast-Path

- **Single-DOI Fast-Path:** When given one standalone DOI, URL, or identifier (PMID/PMCID/arXiv), auto-routes directly to `/sitaka-doi` without requiring `uv` (prefixed with a 1-line routing note).
- **Bulk Pipeline:** Converts `.docx` via stdlib `scripts/docx_to_markdown.py` (body, tables, `footnotes.xml`, `endnotes.xml`), parses English & Indonesian bibliography headings (`Daftar Pustaka`, `Kepustakaan`, `Referensi`, `Sumber Rujukan`, `Rujukan`), runs a **mandatory Parallel DOI Sweep** via `sitaka-mcp` `verify_doi` (including `SKIPPED` books/reports), checks classical Arabic citations via `shamela-mcp` (`M02`), and hands PDF download and completeness checks to `/sitaka-extract` before fact-checking claims.
- **2-Layer Output:** Concise chat summary + `audit_report.md` and validated JSON (`extraction.json`, `verification.json`, optional `fact_check.json`; `citations_viewer_mcp` optional).

### Mode J (`/sitaka-extract`): Lean On-Demand Extraction

- **Prerequisite & Shortcut:** Auto-runs `/sitaka-research` if given only a topic without DOIs/IDs/PDFs; supports bibliography folders containing `daftar-pustaka.md` (extract DOIs → confirm scope → batch JSON via `--input_json_path`, never `--input_json`).
- **3-Phase Pipeline:** Phase 1 downloads OA PDFs/XML/supplements (`get_papers.py --input_json_path`), Phase 2 decomposes PDFs and supplements, including `.pptx`, `.epub`, and `.html` (`process_paper.py`), and runs stdlib `scripts/academic_helper.py check` + `clean` (UTF-8-safe artifact stripping, paragraph reflow, YAML frontmatter), and Phase 3 runs on-demand quote lookup (`academic_helper.py find`) or schema curation (`verify_provenance.py`).
- **Lean Defaults:** Delivers `artikel_bersih.md` by default, `matriks_kutipan.md` on request, and full JSON/CSV/XLSX datasets only when explicitly asked.

### Mode K (`/sitaka-mendeley`): Mendeley Library & CSL Rendering

- Manages a personal Mendeley library through `mendeley-mcp` (duplicate check and confirmation before every write) and reads `.bib`, `.ris`, or CSL-JSON exports.
- Renders `[@key]` markers with 8 bundled CSL styles or any CSL 1.0 file. Note styles produce `[^N]` footnotes with *Ibid./Op. cit.* for `/sitaka-word`.
- `--word-field csl` writes live Mendeley Desktop (Cite-O-Matic) fields. The default output has no live fields.

---

## 6. Common End-to-End Recipes

1. **Topic to Journal-Ready Manuscript:**
   `/sitaka-write` *(auto-orchestrates `/sitaka-research` → `verify_doi` → `/sitaka-gap` D1 → Outline Lock → draft → lite `/sitaka-audit` + `/sitaka-polish`)* → `/sitaka-publish` → `/sitaka-word`
2. **Audit an Existing Draft Before Submission:**
   `/sitaka-audit` → `/sitaka-cite` (replace flagged `[NEEDS_LITERATURE]` or invalid refs) → `/sitaka-polish` → `/sitaka-word`
3. **Classical Arabic + Modern Interdisciplinary Study:**
   `/sitaka-research` (splits into `D01`/`D03` + `M02` `shamela-mcp` and modern facet e.g. `D14`) → `/sitaka-extract` (for modern OA PDFs) → `/sitaka-write` *(skips already-verified research/extract steps)*
4. **Ground & Export an Existing Paragraph to Word:**
   `/sitaka-cite` (copy Option 1 or pick Options 2–6) → `/sitaka-polish` (optional) → `/sitaka-word` (1-column A4 `.docx`) or standalone `.bib`/`.ris`
5. **Substantive Audit & Revision Before Publishing (D2):**
   `/sitaka-gap` (D2) → `/sitaka-doi` / `/sitaka-research` (resolve metadata anomalies & `[NEEDS_LITERATURE]`) → `/sitaka-polish` → `/sitaka-publish` → `/sitaka-word`
6. **Footnoted Thesis or Book from a Mendeley Library:**
   `/sitaka-mendeley` (`md-only`, note style) → `_Footnoted.md` → `/sitaka-word` (`thesis-id` or `book-arabic-rtl`)

---

## 7. Reading Status & Provider Audit Flags

| Flag | Meaning |
|---|---|
| `VERIFIED` | Complete metadata confirmed via authoritative registries (`Crossref`, `OpenAlex`, `Unpaywall`, `OpenCitations`); zero retractions detected. |
| `PARTIAL` / `PARTIAL/VERIFY` | Useful candidate with minor missing registry fields, or verbatim abstract kept from `search_papers` because `verify_doi` returned `abstract: null`. |
| `[PREPRINT]` | Non-peer-reviewed preprint (`arXiv`, `PsyArXiv`, `OSF`, `bioRxiv`, `medRxiv`, `SSRN`) — cite with appropriate caution. |
| `RETRACTED` | Retracted work — surfaced prominently and **never** cited as supporting evidence. |
| `0-hit` | Provider answered cleanly but returned zero matches (often triggers auto-escalation up to `limit: 30` or simpler query syntax). |
| `blocked` | Provider returned an anti-bot challenge (e.g., HTTP 202 HTML on `dblp`) and was skipped safely. |
| `skipped_missing_key` | Provider requires an API key not yet configured in your `.env` (see [API_KEYS_GUIDE.md](API_KEYS_GUIDE.md)). |
| `DIRECT_QUOTE` / `[UNVERIFIED_QUOTE]` | Quoted text attributed to a named author/work; tagged `[UNVERIFIED_QUOTE]` when it cannot be confirmed verbatim in retrieved primary sources or `shamela_open`. |
| `CLAIM TOO STRONG` | Absolute or causal claim exceeding the strength of retrieved evidence; paired with a hedged formulation in `/sitaka-cite` Option 4. |
| `[NEEDS_LITERATURE: ...]` | Claim or gap lacking verified supporting literature in the evaluated corpus (Indonesian synonym: `[BUTUH_LITERATUR: ...]`). |
| `[Q: N/A]` | Journal quartile metadata unavailable from API/registry responses; shown only in Layer 2 reports (never guessed as `Non-Q`). |
| `RECONCILIATION: PASS/FAIL` | End-to-end funnel check (`HARVESTED` → `NORMALIZED` → `DEDUPLICATED` → `UNIQUE` → `CLAIM-QUALIFIED` → `EVIDENCE-READY`) inside `/sitaka-cite` Layer 2 §4. |
| `full_text` / `preview_suspected` / `scanned_or_ocr_needed` | Completeness classification from `/sitaka-extract` (`academic_helper.py check`), also used by `/sitaka-audit` before quoting or fact-checking PDFs. |
| `MISMATCH` / `NOT_FOUND` | Metadata or DOI resolution failure in `/sitaka-audit` (e.g., HTTP 404, wrong-book DOI, or title/author/year discrepancy). |
| `SUPPORTED` / `UNSUPPORTED` / `UNCHECKABLE` | Full-text claim entailment verdict in `/sitaka-audit` Phase 3 (`check_claims_against_fulltext_pdf.py`). |
