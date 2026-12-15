# Sitaka Academic Research Suite

> **25-Provider Academic Research Engine + Sitaka GSD Workflow Suite** — ready for **Antigravity**, **Hermes**, **Claude Code**, **Codex**, **Cursor**, **Windsurf**, **Gemini CLI**, **OpenCode**, **GitHub Copilot**, **Shared Agents** (`~/.agents/skills/`), and **Standalone CLI**.

---

## Architecture

```mermaid
flowchart TD
    User["User / AI Agent (Antigravity, Hermes, Claude, Codex, CLI)"] --> Entry["SKILL.md / CLI (sitaka-research)"]
    Entry --> Wizard["4-Stage Setup Wizard & MCP Auto-Setup (setup_wizard.py)"]
    Wizard --> Env[".env (synced from .env.example)"]
    Entry --> Router["Async Provider Router (25 Providers)"]
    Router --> T1["Tier 1: Free / Polite / Public Pool (18 Providers)"]
    Router --> T2["Tier 2: Free Key (3 Providers: CORE, SciX, Scopus Dev)"]
    Router --> T3["Tier 3: Freemium / Inst. Email / Paid-Only (4 Providers)"]
    Router --> Norm["Normalizer & DOI Deduplicator"]
    Norm --> Out["JSON / Terminal / Citation Matrix"]
    Out --> Author["Sitaka Authoring, Audit & Extraction (Modes E-J: Write, Polish, Publish, Export, Audit, Extract)"]
    User --> GSD["Sitaka GSD Suite (27 Workflows, 12 GSD Skills, 5 Agents)"]
```

Full architectural details are available in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Prerequisites

- **Required:** **Python >= 3.10** (`python` / `py -3` on Windows, `python3` + `python3-venv` on Linux/macOS).
- **Recommended (for Global CLI & MCP):**
  - [`uv` / `uvx`](https://docs.astral.sh/uv/) — for global `sitaka-research` registration (`uv tool install --editable`) and running `arxiv-mcp-server` (requires Python 3.11+) and `paper-search-mcp`.
  - `git` — required if installing `pubmed-mcp` (`aeghnnsw/pubmed-mcp`) in Stage 4 of the wizard.
  - [Node.js](https://nodejs.org/) (`node` / `npm` / `npx`) — required for `scix-mcp` (`npx -y scix-mcp` in `mcp/scix-mcp.json`) and rebuilding `ui/setup-wizard/`.

---

## Quick Installation (6-Step Installer + 4-Stage Wizard)

### Windows (PowerShell)
If PowerShell blocks local script execution, pass `-ExecutionPolicy Bypass`:
```powershell
git clone https://github.com/triwifarma-commits/sitaka-academic-research-suite.git
cd sitaka-academic-research-suite
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Optional Windows installer flags:
- `-Dev` — install development dependencies (`pytest`, `pytest-asyncio`, `build`, `ruff`)
- `-SkipWizard` — skip the interactive wizard (still syncs `.env` from `.env.example`)
- `-Reconfigure` — launch the setup wizard in `--reconfigure` mode
- `-Global` / `-NoGlobal` — register or skip the global `sitaka-research` CLI via `uv` without prompting
- `-Platform <choices>` — e.g., `-Platform auto` (default), `-Platform 1,6`, `-Platform cursor,windsurf`, `-Platform all`, or `-Platform 0` / `-Platform cli` (standalone CLI)
- `-Check` — check prerequisites & run `sitaka-research doctor` without modifying files
- `-Help` — display usage information

### Linux / macOS (Bash)
```bash
git clone https://github.com/triwifarma-commits/sitaka-academic-research-suite.git
cd sitaka-academic-research-suite
chmod +x install.sh && ./install.sh
```

Optional Linux/macOS installer flags: `--dev`, `--skip-wizard`, `--reconfigure`, `--global`, `--no-global`, `--platform <choices>`, `--check`, `--help`.

### What the 6-Step Installer Does
1. **Step 0 — Preflight Check:** Verifies Python >= 3.10, `git`, and `uv`/`uvx`.
2. **Step 1 — Virtualenv & Package:** Creates `.venv` and runs `pip install -e .` (or `pip install -e ".[dev]"` with `--dev` / `-Dev`; optional `pip install -e ".[export]"` adds `python-docx` for `/sitaka-export`).
3. **Step 2 — Global CLI Registration:** If `uv` is available, offers `uv tool install --editable` so `sitaka-research` can be invoked from any directory.
4. **Step 3 — Multi-Platform Skill Install (Stage-and-Swap Idempotent):** Cleanly copies `SKILL.md`, `skills/`, `gsd/`, `mcp/`, and `docs/` via a per-target staging directory to **Antigravity**, **Hermes**, **Claude Code**, **Codex**, **Shared Agents** (`~/.agents/skills/`), **Cursor**, **Windsurf**, **Gemini CLI**, **OpenCode**, and/or **GitHub Copilot** (defaults to `auto`, detecting installed agents + Shared Agents), and syncs the 11 Sitaka command skills top-level (router + Modes A–J).
5. **Step 4 — Sync `.env` & 4-Stage Setup Wizard:**
   - **Stage 1 (Shared Email):** Sets 1 email -> `CROSSREF_EMAIL`, `UNPAYWALL_EMAIL`, and `NCBI_EMAIL` (**18/25 providers immediately READY**; OpenAlex no longer uses polite pool emails).
   - **Stage 2 (Tier Mode & API Key Packages + 3-State Live Ping):** Choose package `[1]` Free No Signup (`SITAKA_TIER_MODE=free`, 18 providers), `[2]` +Free Personal Key (CORE, NASA ADS/SciX, Scopus Free Dev = 21), `[3]` +Freemium Key (SerpAPI, Springer Nature = 23), `[4]` +Institutional Email (IEEE Xplore, S2 Dedicated Key = 24), `[5]` +Full Paid (Web of Science Clarivate = 25), or `[6]` Custom; press `'o'` to open signup URLs in your browser; 3-state live ping (`VALID`/`INVALID`/`UNVERIFIED`).
   - **Stage 3 (API Branches & Optional Upgrades):** Configures OpenAlex mode (Anonymous `$0.10/day` / Free API Key `$1.00/day` / Paid Pay-as-you-go), `CROSSREF_MODE` (`polite` free / `plus` paid with `CROSSREF_PLUS_API_KEY` / `auto`), `SEMANTIC_SCHOLAR_MODE` (`auto`/`public`/`key`), `SPRINGER_API_MODE` (`meta`/`openaccess` — both included in the free Basic Plan), `NASA_ADS_BASE_URL` (`scixplorer`/`adsabs`), `CORE_API_ENDPOINT` (`works`/`outputs`), `WOS_API_MODE` (`expanded`/`starter`), OpenAIRE Graph v2 auth mode, plus optional upgrade/publisher keys (`NCBI_API_KEY`, `ZENODO_ACCESS_TOKEN`, `DOAJ_API_KEY`, `SCOPUS_INSTTOKEN`).
   - **Stage 4 (MCP Auto-Setup):** Safely installs/merges `sitaka-mcp` (built-in 25-provider + SUPP.AI + Shamela server via `sitaka-research mcp`), `pubmed-mcp`, `arxiv-mcp-server`, `paper-search-mcp`, `serpapi-mcp`, `openalex-mcp`, `hal-mcp`, `scix-mcp`, and `shamela-mcp` (official Maktabah Shamela Remote MCP) into **Antigravity**, **Hermes**, **Claude Code**, **Codex**, **Cursor**, **Windsurf**, **Gemini CLI**, **OpenCode**, and **GitHub Copilot** with `*.bak.<timestamp>` backups.
6. **Step 5 — Auto-Doctor & Final Summary:** Runs `sitaka-research doctor` and reminds you to restart your agent if MCP servers were added.

---

## All 25 Academic Providers

See the dedicated [25-Provider Docs & MCP Index](docs/PROVIDERS.md) for quick navigation, or inspect each provider below (all 25 providers are also exposed via [sitaka-mcp.json](mcp/sitaka-mcp.json)):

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
| 13 | **PubMed / NCBI** | Free / Optional Key | `NCBI_EMAIL`, `NCBI_API_KEY` *(optional)* | [pubmed.md](docs/providers/pubmed.md) | [pubmed-mcp.json](mcp/pubmed-mcp.json) | Free 3 req/s without key; free key raises to 10 req/s: https://account.ncbi.nlm.nih.gov/settings/ (click email/username -> *Account Settings* -> *API Key Management*; 1 active key/account) |
| 14 | **Semantic Scholar** | Free Pool / Dedicated Key | `SEMANTIC_SCHOLAR_API_KEY`, `SEMANTIC_SCHOLAR_MODE` | [semantic_scholar.md](docs/providers/semantic_scholar.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | `auto`/`public` free; dedicated 1 RPS key prioritizes institutional emails: https://www.semanticscholar.org/product/api |
| 15 | **CORE** | Freemium Key | `CORE_API_KEY`, `CORE_API_ENDPOINT` | [core.md](docs/providers/core.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | Free key 1,000/day + full-text & paid tiers (`works`/`outputs`): https://core.ac.uk/services/api |
| 16 | **NASA ADS / SciX** | Free Personal Key | `NASA_ADS_API_KEY`, `NASA_ADS_BASE_URL` | [nasa_ads.md](docs/providers/nasa_ads.md) | [scix-mcp.json](mcp/scix-mcp.json) | 5,000 req/day free via SciX + official MCP (`mcp/scix-mcp.json`): https://scixplorer.org/scixhelp/api-scix/ |
| 17 | **Scopus (Elsevier)** | Free Dev Key / Freemium | `SCOPUS_API_KEY` | [scopus.md](docs/providers/scopus.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Free dev key (`STANDARD` view); full abstracts need institutional license/`SCOPUS_INSTTOKEN`: https://dev.elsevier.com/ |
| 18 | **Springer Nature** | Freemium Key | `SPRINGER_API_KEY`, `SPRINGER_API_MODE` | [springer_nature.md](docs/providers/springer_nature.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Free Basic Plan 500/day (`meta` & `openaccess`); Premium/TDM/Pharma paid: https://dev.springernature.com/ |
| 19 | **IEEE Xplore** | Inst. Email Key | `IEEE_API_KEY` | [ieee_xplore.md](docs/providers/ieee_xplore.md) | [paper-search-mcp.json](mcp/paper-search-mcp.json) | **Requires org email/URL** + US business hours manual review (+MCP `paper-search-mcp`); full-text requires sales rep: https://developer.ieee.org/ |
| 20 | **Google Scholar (SerpAPI)** | Freemium Key | `SERPAPI_API_KEY` | [google_scholar.md](docs/providers/google_scholar.md) | [serpapi-mcp.json](mcp/serpapi-mcp.json) | Free 250/mo & paid plans (+MCP): https://serpapi.com/ |
| 21 | **Web of Science (Clarivate)** | Paid Only | `WOS_API_KEY`, `WOS_API_MODE`, `WOS_DATABASE_ID` | [wos.md](docs/providers/wos.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | `expanded` & InCites **require paid license**; `WOS_API_MODE=starter` supports WoS Starter Free Trial (50/day): https://developer.clarivate.com/apis/wos |
| 22 | **DataCite** | Free | *(none required)* | [datacite.md](docs/providers/datacite.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Open DOI registry (500/5m free; 1,000/5m with `User-Agent` email) |
| 23 | **PLOS** | Free | *(none required)* | [plos.md](docs/providers/plos.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Open-access peer-reviewed PLOS journals (7,200/day, 10/min, max 100 rows) |
| 24 | **PubMed Central (PMC OA)** | Free | `NCBI_API_KEY`, `NCBI_EMAIL` *(optional)* | [pmc.md](docs/providers/pmc.md) | [pubmed-mcp.json](mcp/pubmed-mcp.json) | Free full-text archive (`efetch` XML, 3 req/s; key 10 req/s) + `pubmed-mcp`: https://pmc.ncbi.nlm.nih.gov/tools/developers/ |
| 25 | **OpenCitations** | Free (Phase-2 Citation Enricher) | `OPENCITATIONS_ACCESS_TOKEN` *(optional)* | [opencitations.md](docs/providers/opencitations.md) | [sitaka-mcp.json](mcp/sitaka-mcp.json) | Enriches citations (`Index v2`) & direct DOI lookup (`Meta v1`, 180/min free): https://api.opencitations.net/ |

Full instructions for obtaining each API key are in [docs/API_KEYS_GUIDE.md](docs/API_KEYS_GUIDE.md), provider docs/MCP index in [docs/PROVIDERS.md](docs/PROVIDERS.md), and MCP details in [mcp/README.md](mcp/README.md).

---

## CLI Usage

```bash
# Show installed CLI version
sitaka-research --version

# Check .env configuration, API branch modes, MCP tools (uv/uvx/git/npx), and missing keys
sitaka-research doctor
sitaka-research doctor --json

# Show all 25 providers and their current status
sitaka-research list-providers
sitaka-research list-providers --json

# Run the 4-Stage Setup Wizard anytime (add --reconfigure to update existing keys)
sitaka-research setup
sitaka-research setup --reconfigure
sitaka-research setup --check
sitaka-research setup --sync-env
sitaka-research setup --stage 4 --mcp sitaka-mcp hal-mcp --platforms cursor windsurf
sitaka-research setup --stage 4 --mcp all --platforms antigravity --dry-run

# Start the built-in MCP 2025-06-18 stdio server
sitaka-research mcp

# Search across all configured providers (or force free-only mode with --tier free)
sitaka-research search "retrieval augmented generation" --limit 5
sitaka-research search "retrieval augmented generation" --tier free --limit 5

# JSON search on specific providers
sitaka-research search "climate adaptation" --providers openalex crossref arxiv --json

# Verify a DOI against Crossref, OpenAlex, DataCite, Unpaywall & OpenCitations
sitaka-research verify-doi "10.1038/nature12373" --json

# Resolve a DOI, PMID, PMCID, or arXiv ID via exact endpoints
sitaka-research resolve "arXiv:1706.03762" --json

# Optional: install DOCX export support for /sitaka-export (or run via `uv run --with python-docx`)
pip install -e ".[export]"

# SUPP.AI biomedical module (free keyless live API, or offline via SUPP_AI_DATA_DIR)
sitaka-research supp-ai "ginkgo" --limit 10
sitaka-research supp-ai "ginkgo" --with "warfarin" --json

# Maktabah Shamela classical Arabic & Islamic texts (official remote MCP, free keyless)
sitaka-research shamela "المطلق والمقيد" --difficulty easy --json
sitaka-research shamela --open 10641 2424 --json
```

---

## Troubleshooting

- **PowerShell blocks running `install.ps1`:** Run with `powershell -ExecutionPolicy Bypass -File .\install.ps1`.
- **Windows detects the Microsoft Store Python stub:** Install official Python 3.10+ from https://www.python.org/downloads/ (check *Add Python to PATH*), or ensure `py -3` is available. The installer automatically falls back to `py -3` if `python` points to the empty store stub.
- **`sitaka-research` is not recognized in a new terminal:** Ensure global registration via `uv tool install --editable .` was run (and `%USERPROFILE%\.local\bin` or `~/.local/bin` is on `PATH`), or invoke `.venv\Scripts\sitaka-research.exe` (Windows) / `.venv/bin/sitaka-research` (Linux/macOS) directly.
- **MCP servers do not appear in your AI Agent:** Fully restart your AI Agent / IDE after completing Stage 4. For `arxiv-mcp-server`, ensure Python 3.11+ is available for `uvx`.

---

## Development & Testing

Install the development extras (`pip install -e ".[dev]"` or pass `-Dev` / `--dev` to the installer), then run:

```bash
# Run the test suite
pytest

# Lint Python sources and tests (and full repository check)
ruff check src scripts tests
ruff check .

# Build sdist and wheel distributions
python -m build

# Optional: rebuild the bundled Setup Wizard MCP App UI (requires Node.js)
npm --prefix ui/setup-wizard run build
```

---

## Uninstall

1. Remove the skill directory from any installed platforms (e.g., `~/.gemini/config/skills/sitaka-academic-research-suite`, `~/.hermes/skills/sitaka-academic-research-suite`, `~/.claude/skills/sitaka-academic-research-suite`, `~/.codex/skills/sitaka-academic-research-suite`, `~/.agents/skills/sitaka-academic-research-suite`).
2. If registered globally via `uv`, run: `uv tool uninstall sitaka-academic-research-suite`.
3. If you installed `pubmed-mcp` / arXiv storage via the wizard, remove `~/.sitaka/` and the corresponding entries in `mcp_config.json` (previous backups are saved as `*.bak.<timestamp>`).
4. Delete the local `sitaka-academic-research-suite/` repository directory.

---

## Repository Structure

```text
sitaka-academic-research-suite/
├── SKILL.md                  # Master manifest for AI Agents
├── README.md                 # Main documentation
├── LICENSE                   # MIT License
├── THIRD_PARTY_NOTICES.md    # Upstream MIT / Apache-2.0 / CC BY-NC 4.0 notices
├── MANIFEST.in               # Source distribution (sdist) inclusion rules
├── pyproject.toml            # Python packaging (zero pydantic / Rust build)
├── requirements.txt          # Editable install requirement (-e .)
├── uv.lock                   # Locked dependency graph
├── .env.example              # API key template, 25-provider branch options, & SUPP_AI_DATA_DIR
├── install.ps1               # 6-step Windows installer
├── install.sh                # 6-step Linux/macOS installer
├── src/sitaka_research/      # 25-provider engine + SUPP.AI + Shamela + Setup Core + MCP App UI + CLI
│   ├── __init__.py
│   ├── py.typed              # PEP 561 typed package marker
│   ├── config.py
│   ├── models.py
│   ├── citations.py
│   ├── resolver.py
│   ├── supp_ai.py
│   ├── shamela.py            # Maktabah al-Shamela remote MCP companion client
│   ├── setup_core.py         # Shared 4-stage setup & MCP config core
│   ├── mcp_prompts.py        # Prompts & completions for Sitaka Modes A-J
│   ├── mcp_server.py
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
│   ├── package.json
│   ├── index.html
│   ├── styles.css
│   ├── main.ts
│   └── build.mjs
├── scripts/
│   └── setup_wizard.py       # 4-stage setup wizard CLI + MCP auto-setup
├── mcp/                      # Verified MCP templates, README, & Antigravity plugin
│   └── antigravity-plugin/   # Ready-to-deploy Antigravity plugin bundle
├── skills/                   # 11 Sitaka command skills (router + Modes A-J)
├── gsd/                      # Bundled Sitaka GSD suite
│   ├── README.md             # Bundled GSD index
│   ├── workflows/            # 27 Sitaka GSD workflows
│   ├── skills/               # 12 GSD methodology skills
│   └── agents/               # 5 Sitaka GSD subagent specs
├── docs/
│   ├── ARCHITECTURE.md
│   ├── API_KEYS_GUIDE.md
│   ├── PROVIDERS.md
│   └── providers/
└── tests/                    # Unit tests (pytest)
```

## License
MIT License — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
