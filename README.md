<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-light.svg" />
  <img alt="Sitaka Academic Research Suite" src="docs/assets/banner-light.svg" width="100%" />
</picture>

# Sitaka Academic Research Suite

**Stop hallucinated citations — verified academic research across 25 scholarly databases, from literature discovery to journal-ready DOCX, built for researchers and AI agents.**

[![CI](https://github.com/triwifarma-commits/sitaka-academic-research-suite/actions/workflows/ci.yml/badge.svg)](https://github.com/triwifarma-commits/sitaka-academic-research-suite/actions/workflows/ci.yml)
[![Release](https://img.shields.io/badge/release-v1.3.1-10B981.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-0F4C81.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0F4C81.svg)](pyproject.toml)

<p>
  <a href="#quick-start">Quick Start</a> ·
  <a href="docs/SKILLS_GUIDE.md">Skills Guide</a> ·
  <a href="#11-core-academic-modes">11 Modes (A–K)</a> ·
  <a href="#25-academic-providers">25 Providers</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#cli-usage">CLI Usage</a> ·
  <a href="#how-to-cite">How to Cite</a>
</p>

</div>

---

## Why Sitaka?

**Sitaka** unifies **25 scholarly databases**, **biomedical & classical heritage companions**, **10 MCP servers**, and **11 end-to-end academic modes** behind a single CLI, MCP server, and desktop Setup Wizard.

- **Zero-Hallucination Integrity:** Every DOI, author, year, venue, abstract, and page tier is verified against live scholarly APIs. Retracted papers, blocked providers, and missing literature gaps (`[NEEDS_LITERATURE: ...]`) are surfaced transparently instead of guessed.
- **Academic-Ready Citation UX (`/sitaka-cite`):** Two-layer output keeps chat clean with ready-to-paste APA 7th prose, a pure bibliography (Prestige Firewall), and one-step handoffs to `/sitaka-word` (`.docx`), `.bib`/`.ris`, and `/sitaka-polish` — while archiving 6 variations, verbatim evidence tables, Routing Plans, and reconciliation funnels in Markdown.
- **Lean Gap Analysis & Non-Destructive Audit (`/sitaka-gap`):** Two-layer output separates concise chat summaries from portable Markdown reports (`_gap.md` for D1 with light-touch matrix reuse; `_audit.md` for D2 with quick citation/length checks, drop-in revisions, and zero-overlap handoffs).
- **Guided Modular Drafting (`/sitaka-write`):** Mini-interview (`ask_question`) locks topic, mode (IMRaD vs. Essay), language, and outline before drafting; orchestrates two-tiered pre-writing gates (`/sitaka-research`, `verify_doi`, `/sitaka-extract`, `/sitaka-gap` D1) and automatically runs lite `/sitaka-audit` + `/sitaka-polish` on every finished draft.
- **3-Gate Journal Publishing (`/sitaka-publish`):** Locks target venue & official guidelines before editing, runs stdlib pre-flight hygiene (`manuscript_stats.py` dual word/char counts, `[^N]` parity, dash/blinding checks) + mock peer review, and packages venue-specific blinded/named submission folders.
- **Hardened Audit & Lean Extraction (`/sitaka-audit`, `/sitaka-extract`):** Single-DOI fast-path to `/sitaka-doi`, stdlib `.docx` + Indonesian bibliography headings, parallel `verify_doi` sweep, Shamela `M02` checks, plus completeness-checked `artikel_bersih.md` clean copies (`academic_helper.py`).
- **25 Databases + Specialized Companions:** Query **18 free scholarly databases** out of the box with just 1 email — plus optional keys for Scopus, Springer Nature, IEEE Xplore, NASA ADS / SciX, and Web of Science. Includes **SUPP.AI** (supplement–drug interactions) and **Maktabah al-Shamela** (8,000+ classical Arabic & Islamic texts).
- **1-Line Install + Desktop Setup Wizard:** No repo clone or manual JSON editing. Install in one command, enter one email, validate optional API keys live, and sync skills + MCP configs safely with automatic `*.bak.<timestamp>` backups.
- **Multi-Agent Ready:** Works natively across **Antigravity**, **Hermes**, **Claude Code**, **Codex**, **Cursor**, **Windsurf**, **Gemini CLI**, **OpenCode**, **GitHub Copilot**, **Shared Agents** (`~/.agents/skills/`), and **Standalone CLI**.

---

## 11 Core Academic Modes

Invoke the central router `/sitaka` ([skills/sitaka/SKILL.md](skills/sitaka/SKILL.md)) or jump directly into any specialized mode:

| Mode | Command | What It Does | Primary Deliverable |
|---|---|---|---|
| **A. Literature Research** | [`/sitaka-research`](skills/sitaka-research/SKILL.md) | Broad survey, thematic clustering, 4-gate evidence screening | 6-Section Master Report with verified citations & excluded list |
| **B. Draft Citation Assistant** | [`/sitaka-cite`](skills/sitaka-cite/SKILL.md) | Grounds draft paragraphs/claims with real scholarly citations | Clean academic chat view (APA 7th + pure bibliography + handoff) & full Layer 2 report (6 variations, verbatim table, Funnel, optional `.bib`/`.ris`) |
| **C. DOI Verification** | [`/sitaka-doi`](skills/sitaka-doi/SKILL.md) | Verifies a single DOI, URL, or explicit paper citation | Metadata Integrity Card + OA PDF link + APA 7th / Chicago |
| **D. Gap Analysis & Revision** | [`/sitaka-gap`](skills/sitaka-gap/SKILL.md) | Maps literature gaps or audits a manuscript draft | Two-layer output (chat + `.md`): 3-Axis Gap Map (D1) or 9-Dim Audit + drop-in revisions (D2) with zero-overlap handoffs |
| **E. Academic Drafting** | [`/sitaka-write`](skills/sitaka-write/SKILL.md) | Modular drafting orchestrator (mini-interview, two-track pre-write, IMRaD/essay) | Source-grounded draft + auto lite-audit & `/sitaka-polish` + 1:1 APA 7th bibliography |
| **F. Bilingual Prose Polish** | [`/sitaka-polish`](skills/sitaka-polish/SKILL.md) | Refines EN/ID prose (`.md`, `.docx`, or text), removes AI-slop & calques with auto-preset | Non-destructive `*-polished` file (XML-safe `.docx` via `docx_sync.py`) + 4-block metrics & audit report |
| **G. Journal Publishing** | [`/sitaka-publish`](skills/sitaka-publish/SKILL.md) | 3-gate workflow (Target Lock → Pre-Flight Hygiene via `manuscript_stats.py` & Mock Review → Submission Pack) + optional rebuttal | `sitaka_publish_report.md`, `<journal_slug>/` blinded/named pack, guideline table, mock review, rebuttal matrix |
| **H. Compilation & DOCX Export** | [`/sitaka-word`](skills/sitaka-word/SKILL.md) | Multi-chapter merge, native `word/footnotes.xml`, 10 academic/book/RTL presets, `--blind` scrub | Unified `.md` (0 orphan refs/notes) + verified 1-column A4 `.docx` |
| **I. Bibliography Audit** | [`/sitaka-audit`](skills/sitaka-audit/SKILL.md) | Audits PDF/MD/DOCX (EN/ID headings), Parallel DOI Sweep (`verify_doi`), Shamela (`M02`), claim fact-check, 1-DOI fast-path → `/sitaka-doi` | 2-layer output (concise chat + `audit_report.md` & validated JSON; optional viewer) |
| **J. Full-Text & Data Extraction** | [`/sitaka-extract`](skills/sitaka-extract/SKILL.md) | Downloads PDFs/supplements, detects `full_text`/`preview_suspected`/`scanned_or_ocr_needed`, searches cross-line quotes (`academic_helper.py`) | Default `artikel_bersih.md`, `matriks_kutipan.md` on request, optional JSON/CSV/XLSX dataset |
| **K. Mendeley & CSL Citations** | [`/sitaka-mendeley`](skills/sitaka-mendeley/SKILL.md) | Manages Mendeley library via `mendeley-mcp`; renders `[@key]` markers with 8 bundled CSL styles (*Ibid./Op. cit.*) & optional Cite-O-Matic fields | `_Footnoted.md` (`[^N]`) for `/sitaka-word`, or `.docx` with live Mendeley Desktop fields |

### Companion Modules & Bundled GSD Suite
- **SUPP.AI** — Live or offline (`SUPP_AI_DATA_DIR`) biomedical supplement–drug interaction lookup with evidence level and `RETRACTED` flags.
- **Maktabah al-Shamela** — Read-only remote MCP access to 8,000+ classical Arabic & Islamic texts with verified `shamela.ws/book/{book_id}/{page_id}` page links.
- **10 Bundled MCP Templates** — Built-in zero-dependency `sitaka-mcp` plus ready-to-merge templates for PubMed, arXiv, Paper Search, SerpAPI, OpenAlex, HAL, SciX, Shamela, and Mendeley ([mcp/README.md](mcp/README.md)).
- **Sitaka GSD Suite** — 27 workflows, 12 methodology skills, and 5 subagent specs for structured, empirically verified multi-step execution ([gsd/README.md](gsd/README.md)).

---

## Quick Start

### Prerequisites
- **None for Automated Installer.** Both `install.ps1` and `install.sh` automatically install Astral [`uv`](https://docs.astral.sh/uv/) (which provides an isolated Python >= 3.10) and launch the **Sitaka Setup Wizard**.
- **Optional (only needed if you enable specific companion MCPs in Step 4):**
  - `git` — for `pubmed-mcp` (`aeghnnsw/pubmed-mcp`).
  - [Node.js](https://nodejs.org/) (`npx`) — for `scix-mcp`.

### Option 1: Automated Installer (Recommended)

Download the installer script first, review it if desired, then run it.

**Windows (PowerShell):**
```powershell
Invoke-WebRequest -Uri https://raw.githubusercontent.com/triwifarma-commits/sitaka-academic-research-suite/v1.3.1/install.ps1 -OutFile install.ps1
Get-Content .\install.ps1   # Optional: review before running
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

**macOS / Linux:**
```bash
curl -LsSf https://raw.githubusercontent.com/triwifarma-commits/sitaka-academic-research-suite/v1.3.1/install.sh -o install.sh
less install.sh             # Optional: review before running
sh ./install.sh
```

The installer sets up `uv`, installs `sitaka-research` (engine, 12 Sitaka skills, GSD workflows, and MCP templates), and opens the **Sitaka Setup Wizard**:
1. **Overview** — Inspect all 25 scholarly databases and readiness status.
2. **Email** — Enter 1 email to unlock **18/25 free databases** immediately (`CROSSREF_EMAIL`, `UNPAYWALL_EMAIL`, `NCBI_EMAIL`).
3. **API Keys (Optional)** — Add free/freemium/institutional keys with 3-state live validation (`VALID` / `INVALID` / `UNVERIFIED`).
4. **Advanced (Optional)** — Fine-tune API branch modes and rate-limit upgrades.
5. **Connect AI** — Select your AI app(s) -> **Preview Setup** -> **Apply Setup** to sync **12 Sitaka Skills + GSD** and merge **MCP servers** (with automatic `*.bak.<timestamp>` backups).
6. **Finish** — Run a live quick check (`doctor` + DOI verification), optionally create a Desktop shortcut, and close.

### Option 2: Already Have `uv`? (2 Lines, No Clone)

```bash
uv tool install https://github.com/triwifarma-commits/sitaka-academic-research-suite/archive/refs/tags/v1.3.1.zip
sitaka-research setup
```

> Pass `--cli` for the interactive terminal wizard, or `--no-wizard` / `-NoWizard` to skip launching setup. Both installers default to release tag `v1.3.1`, accept `-Ref` / `--ref` (tag, 40-char commit SHA, or branch such as `main`), and support SHA-256 verification via `.\install.ps1 -Sha256 <64-hex>` or `./install.sh --sha256 <64-hex>`.
>
> **Stay updated:** Click **Watch → Custom → Releases** on GitHub for email notifications on new releases. `sitaka-research doctor`, `sitaka-mcp`, and the Setup Wizard also check `releases/latest` at most once every 24 hours (disable with `SITAKA_NO_UPDATE_CHECK=1`). Close AI apps that use `sitaka-mcp` before upgrading, because a running server can block the install.

---

## Architecture

```mermaid
flowchart TD
    User["User / AI Agent (10 Platforms / CLI)"] --> Entry["SKILL.md / 12 Skills / CLI (sitaka-research)"]
    User --> MCP["Built-in MCP Server (mcp_server.py + mcp_prompts.py)"]
    User --> GSD["Sitaka GSD Suite (27 Workflows, 12 Skills, 5 Agents)"]

    Entry --> Wizard["Setup Wizard (setup_core.py / setup_cli.py / setup_gui.py)"]
    MCP --> Wizard
    Wizard --> Env[".env & Host MCP Configs"]

    Entry --> Router["Async Provider Router (25 Providers)"]
    MCP --> Router
    Router --> P1["Phase 1: 23 Parallel Search Providers (Tier 1-3)"]
    P1 --> Norm["Normalizer & DOI/Title Deduplicator"]
    Norm --> P2["Phase 2 Enrichers: Unpaywall + OpenCitations"]
    P2 --> Out["JSON / Terminal / Citation Matrix"]

    Entry --> Verify["DOI Resolver & Citations (resolver.py, citations.py)"]
    MCP --> Verify
    Entry --> Comp["Companions (SUPP.AI, Shamela, mendeley-mcp)"]
    MCP --> Comp

    Out --> Modes["Sitaka Modes E-K (Write, Polish, Publish, Word, Audit, Extract, Mendeley)"]
    Verify --> Modes
    Comp --> Modes
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for deep technical details.

---

## 25 Academic Providers

All 25 providers are exposed through the built-in [sitaka-mcp.json](mcp/sitaka-mcp.json) server and the async CLI router.

| Tier | Count | Databases |
|---|---:|---|
| **Tier 1 — Free / Polite / Public** | **18** | OpenAlex, Crossref, arXiv, Unpaywall *(OA PDF enricher)*, Europe PMC, DOAJ, DBLP, OpenAIRE, ERIC, HAL Open Science, Zenodo, bioRxiv / medRxiv, PubMed / NCBI, Semantic Scholar *(public pool / key)*, DataCite, PLOS, PubMed Central (PMC OA), OpenCitations *(citation enricher)* |
| **Tier 2 — Free Personal Key** | **3** | CORE, NASA ADS / SciX, Scopus *(Elsevier Free Dev)* |
| **Tier 3 — Freemium / Inst. / Paid** | **4** | Springer Nature, Google Scholar *(SerpAPI)*, IEEE Xplore *(inst. email)*, Web of Science *(Clarivate)* |

<details>
<summary><strong>View full 25-provider matrix (env vars, docs, MCP templates & signup links)</strong></summary>

| # | Provider | Tier | Env Variable(s) | Docs | MCP | Notes & Signup Link |
|---|---|---|---|---|---|---|
| 1 | **OpenAlex** | Free (Anonymous / Free Key) | `OPENALEX_API_KEY`, `OPENALEX_EMAIL` *(legacy)* | [openalex.md](docs/providers/openalex.md) | [openalex-mcp.json](mcp/openalex-mcp.json) | Anonymous `$0.10/day` keyless; Free Key `$1.00/day` (10x budget) + official MCP: https://openalex.org/settings/api-key |
| 2 | **Crossref** | Free / Polite | `CROSSREF_EMAIL`, `CROSSREF_MODE`, `CROSSREF_PLUS_API_KEY` | [crossref.md](docs/providers/crossref.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | `auto`/`polite` (free) or `plus` (paid): https://manage.crossref.org/keys |
| 3 | **arXiv** | Free | *(none required)* | [arxiv.md](docs/providers/arxiv.md) | [arxiv-mcp.json](mcp/arxiv-mcp.json) | Ready out of the box (3s rate limit) |
| 4 | **Unpaywall** | Free (Phase-2 DOI Enricher) | `UNPAYWALL_EMAIL` | [unpaywall.md](docs/providers/unpaywall.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Enriches OA PDF links from DOIs in search results (`/v2/<doi>`, `/v2/search` retired): https://unpaywall.org/products/api |
| 5 | **Europe PMC** | Free | *(none required)* | [europe_pmc.md](docs/providers/europe_pmc.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Ready out of the box (timeout 45s; EBI servers can be slow) |
| 6 | **DOAJ** | Free | `DOAJ_API_KEY` *(optional publisher)* | [doaj.md](docs/providers/doaj.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Free search without key (CC0); key is for publisher CRUD only: https://doaj.org/api/v4/docs |
| 7 | **DBLP** | Free | *(none required)* | [dblp.md](docs/providers/dblp.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | CS bibliography (public endpoint may return HTTP 202 anti-bot gate) |
| 8 | **OpenAIRE** | Free (60/hr – 7,200/hr) | `OPENAIRE_CLIENT_ID`, `OPENAIRE_CLIENT_SECRET`, `OPENAIRE_REFRESH_TOKEN`, `OPENAIRE_ACCESS_TOKEN` *(optional)* | [openaire.md](docs/providers/openaire.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Graph v2 free 60 req/hr; free registration for 7,200 req/hr: https://develop.openaire.eu/personal-info |
| 9 | **ERIC** | Free | *(none required)* | [eric.md](docs/providers/eric.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Ready out of the box |
| 10 | **HAL Open Science** | Free | *(none required)* | [hal.md](docs/providers/hal.md) | [hal-mcp.json](mcp/hal-mcp.json) | Ready out of the box + official CCSD MCP (`mcp/hal-mcp.json`) |
| 11 | **Zenodo** | Free / Token | `ZENODO_ACCESS_TOKEN` *(optional)* | [zenodo.md](docs/providers/zenodo.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Free 25/page (60/min); optional token 100/page (100/min): https://zenodo.org/account/settings/applications/tokens/new/ |
| 12 | **bioRxiv / medRxiv** | Free | *(none required)* | [biorxiv.md](docs/providers/biorxiv.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | Ready out of the box (scans last 365-day window) |
| 13 | **PubMed / NCBI** | Free / Optional Key | `NCBI_EMAIL`, `NCBI_API_KEY` *(optional)* | [pubmed.md](docs/providers/pubmed.md) | [pubmed-mcp.json](mcp/pubmed-mcp.json) | Free 3 req/s without key; free key raises to 10 req/s: https://account.ncbi.nlm.nih.gov/settings/ |
| 14 | **Semantic Scholar** | Free Pool / Dedicated Key | `SEMANTIC_SCHOLAR_API_KEY`, `SEMANTIC_SCHOLAR_MODE` | [semantic_scholar.md](docs/providers/semantic_scholar.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | `auto`/`public` free; dedicated 1 RPS key prioritizes institutional emails: https://www.semanticscholar.org/product/api |
| 15 | **CORE** | Freemium Key | `CORE_API_KEY`, `CORE_API_ENDPOINT` | [core.md](docs/providers/core.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | Free key 1,000/day + full-text & paid tiers (`works`/`outputs`): https://core.ac.uk/services/api |
| 16 | **NASA ADS / SciX** | Free Personal Key | `NASA_ADS_API_KEY`, `NASA_ADS_BASE_URL` | [nasa_ads.md](docs/providers/nasa_ads.md) | [scix-mcp.json](mcp/scix-mcp.json) | 5,000 req/day free via SciX + official MCP (`mcp/scix-mcp.json`): https://scixplorer.org/scixhelp/api-scix/ |
| 17 | **Scopus (Elsevier)** | Free Dev Key / Freemium | `SCOPUS_API_KEY` | [scopus.md](docs/providers/scopus.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Free dev key (`STANDARD` view); full abstracts need institutional license/`SCOPUS_INSTTOKEN`: https://dev.elsevier.com/ |
| 18 | **Springer Nature** | Freemium Key | `SPRINGER_API_KEY`, `SPRINGER_API_MODE` | [springer_nature.md](docs/providers/springer_nature.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Free Basic Plan 500/day (`meta` & `openaccess`); Premium/TDM/Pharma paid: https://dev.springernature.com/ |
| 19 | **IEEE Xplore** | Inst. Email Key | `IEEE_API_KEY` | [ieee_xplore.md](docs/providers/ieee_xplore.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | **Requires org email/URL** + US business hours manual review; full-text requires sales rep: https://developer.ieee.org/ |
| 20 | **Google Scholar (SerpAPI)** | Freemium Key | `SERPAPI_API_KEY` | [google_scholar.md](docs/providers/google_scholar.md) | [serpapi-mcp.json](mcp/serpapi-mcp.json) | Free 250/mo & paid plans (+MCP): https://serpapi.com/ |
| 21 | **Web of Science (Clarivate)** | Paid Only | `WOS_API_KEY`, `WOS_API_MODE`, `WOS_DATABASE_ID` | [wos.md](docs/providers/wos.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | `expanded` & InCites **require paid license**; `WOS_API_MODE=starter` supports WoS Starter Free Trial (50/day): https://developer.clarivate.com/apis/wos |
| 22 | **DataCite** | Free | *(none required)* | [datacite.md](docs/providers/datacite.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Open DOI registry (500/5m free; 1,000/5m with `User-Agent` email) |
| 23 | **PLOS** | Free | *(none required)* | [plos.md](docs/providers/plos.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Open-access peer-reviewed PLOS journals (7,200/day, 10/min, max 100 rows) |
| 24 | **PubMed Central (PMC OA)** | Free | `NCBI_API_KEY`, `NCBI_EMAIL` *(optional)* | [pmc.md](docs/providers/pmc.md) | [pubmed-mcp.json](mcp/pubmed-mcp.json) | Free full-text archive (`efetch` XML, 3 req/s; key 10 req/s) + `pubmed-mcp`: https://pmc.ncbi.nlm.nih.gov/tools/developers/ |
| 25 | **OpenCitations** | Free (Phase-2 Citation Enricher) | `OPENCITATIONS_ACCESS_TOKEN` *(optional)* | [opencitations.md](docs/providers/opencitations.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Enriches citations (`Index v2`) & direct DOI lookup (`Meta v1`, 180/min free): https://api.opencitations.net/ |

</details>

Guides: [25-Provider Docs & MCP Index](docs/PROVIDERS.md) · [API Keys Guide](docs/API_KEYS_GUIDE.md) · [MCP Setup Notes](mcp/README.md)

---

## CLI Usage

```bash
# Diagnostics & provider status
sitaka-research --version
sitaka-research doctor
sitaka-research list-providers

# Launch Setup Wizard anytime (desktop GUI by default; --cli for terminal)
sitaka-research setup
sitaka-research setup --cli
sitaka-research setup --stage 4 --mcp all --platforms antigravity --dry-run

# Preview, then remove an MCP server (backs up the config, keeps saved logins)
sitaka-research setup --uninstall --mcp mendeley-mcp --platforms antigravity --dry-run

# Start built-in MCP 2025-06-18 stdio server
sitaka-research mcp

# Search papers across all configured providers (or --tier free)
sitaka-research search "retrieval augmented generation" --limit 5
sitaka-research search "climate adaptation" --providers openalex crossref arxiv --json

# Verify a DOI or resolve DOI / PMID / PMCID / arXiv ID
sitaka-research verify-doi "10.1038/nature12373" --json
sitaka-research resolve "arXiv:1706.03762" --json

# SUPP.AI biomedical supplement–drug interactions (keyless live API or offline)
sitaka-research supp-ai "ginkgo" --with "warfarin" --json

# Maktabah al-Shamela classical Arabic & Islamic texts (keyless remote MCP)
sitaka-research shamela "المطلق والمقيد" --difficulty easy --json
sitaka-research shamela --open 10641 2424 --json
```

> Optional DOCX export extra for `/sitaka-word`: `pip install -e ".[export]"` (or `uv run --with python-docx`).

---

## Development & Testing

```bash
pip install -e ".[dev]"
pytest
ruff check src tests
python -m build
```

Optional: rebuild the bundled Setup Wizard MCP App UI (requires Node.js):

```bash
npm --prefix ui/setup-wizard run build
```

---

<details>
<summary><strong>Troubleshooting</strong></summary>

- **PowerShell blocks running `install.ps1`:** Run with `powershell -ExecutionPolicy Bypass -File .\install.ps1`.
- **Windows detects the Microsoft Store Python stub:** Install official Python 3.10+ from https://www.python.org/downloads/ (check *Add Python to PATH*), or ensure `py -3` is available. The installer automatically falls back to `py -3` if `python` points to the empty store stub.
- **`sitaka-research` is not recognized in a new terminal:** Ensure global registration via `uv tool install --editable .` was run (and `%USERPROFILE%\.local\bin` or `~/.local/bin` is on `PATH`), or invoke `.venv\Scripts\sitaka-research.exe` (Windows) / `.venv/bin/sitaka-research` (Linux/macOS) directly.
- **MCP servers do not appear in your AI Agent:** Fully restart your AI Agent / IDE after completing Stage 4. For `arxiv-mcp-server`, ensure Python 3.11+ is available for `uvx`.

</details>

<details>
<summary><strong>Repository Structure</strong></summary>

```text
sitaka-academic-research-suite/
├── SKILL.md                  # Master manifest for AI Agents
├── README.md                 # Main documentation
├── CHANGELOG.md              # Release history
├── SECURITY.md               # Security policy & vulnerability reporting
├── LICENSE                   # MIT License
├── THIRD_PARTY_NOTICES.md    # Upstream MIT / Apache-2.0 / CC BY-NC 4.0 notices
├── MANIFEST.in               # Source distribution (sdist) inclusion rules
├── pyproject.toml            # Python packaging (zero pydantic / Rust build)
├── setup.py                  # Bundles skills, GSD, MCP templates & docs into wheels
├── requirements.txt          # Editable install requirement (-e .)
├── uv.lock                   # Locked dependency graph
├── .env.example              # API key template, 25-provider branch options, & SUPP_AI_DATA_DIR
├── install.ps1               # Automated Windows uv bootstrap & setup launcher
├── install.sh                # Automated Linux/macOS uv bootstrap & setup launcher
├── src/sitaka_research/      # 25-provider engine + SUPP.AI + Shamela + Setup Core + MCP App UI + CLI
│   ├── __init__.py
│   ├── py.typed              # PEP 561 typed package marker
│   ├── config.py
│   ├── models.py
│   ├── citations.py
│   ├── resolver.py
│   ├── supp_ai.py
│   ├── shamela.py            # Maktabah al-Shamela remote MCP companion client
│   ├── setup_core.py         # Shared 4-stage setup, skills stage-and-swap & MCP config core
│   ├── setup_cli.py          # Interactive terminal 4-stage setup wizard CLI
│   ├── setup_gui.py          # Zero-dependency standalone window server (local HTTP + App Mode)
│   ├── mcp_prompts.py        # Prompts & completions for Sitaka Modes A-K
│   ├── mcp_server.py
│   ├── update_check.py       # Cached GitHub Releases notifier (24h TTL, 2s timeout)
│   ├── cli.py
│   ├── ui/
│   │   └── setup_wizard.html # Bundled Setup Wizard MCP App HTML
│   └── providers/
│       ├── base.py           # BaseProvider, Phase2Enricher, ProviderBlockedError
│       ├── http.py           # Shared retry/backoff, Retry-After, LoopBoundLock
│       ├── parsing.py        # Shared pure normalization helpers
│       ├── general.py        # OpenAlex, Crossref, DOAJ, DBLP, DataCite
│       ├── biomedical.py     # PubMed, PMC, Europe PMC, PLOS
│       ├── preprints.py      # arXiv, bioRxiv / medRxiv
│       ├── repositories.py   # OpenAIRE, ERIC, HAL, Zenodo
│       ├── commercial.py     # Semantic Scholar, CORE, NASA ADS, Scopus, Springer, IEEE, Scholar, WoS
│       ├── enrichers.py      # Unpaywall, OpenCitations (Phase-2 DOI enrichers)
│       ├── registry.py       # Central 25-provider router & deduplicator
│       ├── free_providers.py # Backwards-compatible re-export shim
│       └── keyed_providers.py# Backwards-compatible re-export shim
├── ui/setup-wizard/          # Setup Wizard MCP App frontend sources (esbuild)
├── mcp/                      # Verified MCP templates, README, & Antigravity plugin
├── skills/                   # 12 Sitaka command skills (router, Modes A-K)
├── gsd/                      # Bundled Sitaka GSD suite (27 workflows, 12 skills, 5 agents)
├── docs/                     # Architecture, API keys guide, provider index & specs
└── tests/                    # Unit, security, packaging & MCP parity tests (pytest)
```

</details>

<details>
<summary><strong>Uninstall</strong></summary>

1. Remove the MCP entries first, while the CLI is still installed: `sitaka-research setup --uninstall --mcp all --platforms antigravity --remove-venv` (add `--dry-run` to preview; each config is backed up as `*.bak.<timestamp>`). Hermes and Codex get a ready-made `mcp remove` command instead. To delete a saved Mendeley login too, run `mendeley-auth logout` before this step, because `--remove-venv` deletes that helper.
2. Remove the suite directory from any installed platforms (e.g., `~/.gemini/config/skills/sitaka-academic-research-suite`, `~/.hermes/skills/sitaka-academic-research-suite`, `~/.claude/skills/sitaka-academic-research-suite`, `~/.codex/skills/sitaka-academic-research-suite`, `~/.agents/skills/sitaka-academic-research-suite`), plus the 12 command skills beside it (`sitaka` and `sitaka-*`).
3. If registered globally via `uv`, run: `uv tool uninstall sitaka-academic-research-suite`.
4. Remove `~/.sitaka/` to delete the downloaded arXiv papers and any remaining isolated MCP environments.
5. Delete the local `sitaka-academic-research-suite/` repository directory.

</details>

---

## Contributing & Security

- **Bug reports & feature requests:** Open an issue on [GitHub Issues](https://github.com/triwifarma-commits/sitaka-academic-research-suite/issues).
- **Pull requests:** Keep changes focused, ensure `pytest` and `ruff check src tests` pass, and follow existing zero-hallucination and security boundaries.
- **Security vulnerabilities:** Do **not** open a public issue. Follow the reporting instructions in [SECURITY.md](SECURITY.md).

## How to Cite

If you use Sitaka Academic Research Suite in your research workflow or publication, please cite:

```bibtex
@software{sitaka_academic_research_suite_2026,
  title   = {Sitaka Academic Research Suite},
  author  = {{Sitaka Academic Research Suite Contributors}},
  year    = {2026},
  version = {1.3.1},
  url     = {https://github.com/triwifarma-commits/sitaka-academic-research-suite},
  license = {MIT}
}
```

## License

MIT License — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
