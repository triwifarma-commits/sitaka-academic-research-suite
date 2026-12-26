# Access & API Key Guide (25 Providers — Real-World Classification)

Run `sitaka-research setup` for the interactive Setup Wizard desktop window (or `sitaka-research setup --cli` for terminal mode) with automatic live key checks — or launch the interactive **Setup Wizard MCP App** via `open_setup_wizard` inside an MCP App host (Antigravity `aux_pane` / `global` sidebar). Use `--reconfigure` to update existing keys, `--check` to inspect the status of all 25 providers, or set `SITAKA_TIER_MODE=free` in `.env` (or pass `--tier free`) to restrict searches to free providers only (`balanced` is the default; valid modes: `free`, `balanced`, `full`).

---

## 1. Free Without an API Key (18 Providers)

**15 providers** run immediately out of the box with no key or email required (`READY` by default): **OpenAlex** (anonymous `$0.10/day`), **arXiv**, **Europe PMC** *(EBI servers can be slow; timeout 45s)*, **DOAJ**, **DBLP** *(public endpoint may return HTTP 202 anti-bot challenge)*, **OpenAIRE** (60 req/hr free), **ERIC**, **HAL Open Science**, **Zenodo** (25/page free), **bioRxiv/medRxiv**, **Semantic Scholar** (public shared pool), **DataCite** (500/5m free; 1,000/5m automatically if an email is configured), **PLOS** (max 100 rows, 7,200/day, 10/min), **PubMed Central (PMC OA — `efetch` XML + `pubmed-mcp`)**, and **OpenCitations** (Phase-2 Citation Enricher + direct DOI lookup via `Meta v1`/`Index v2`, 180 req/min free).

Adding **1 shared email** in Stage 1 of the wizard brings **all 18/25 Tier 1 providers** to `READY` (configuring `CROSSREF_EMAIL`, `UNPAYWALL_EMAIL`, and `NCBI_EMAIL`):
- **OpenAlex (`OPENALEX_API_KEY` recommended, `OPENALEX_EMAIL` legacy/optional):** Free anonymous `$0.10/day` (no key); a **Free API Key** (no credit card required) at https://openalex.org/settings/api-key increases your budget 10× to `$1.00/day` & 30 req/s (the legacy `mailto=` polite pool is deprecated). Supports official MCP `mcp/openalex-mcp.json`.
- **Crossref (`CROSSREF_EMAIL` / `CROSSREF_MODE` / optional paid `CROSSREF_PLUS_API_KEY`):** Free *Polite Pool* (`polite`/`auto`); *Metadata Plus* is a paid tier at https://manage.crossref.org/keys.
- **Unpaywall (`UNPAYWALL_EMAIL`):** Free email required (no signup). Runs as a **Phase-2 DOI → PDF Enricher** (`/v2/<doi>`, since `/v2/search` returned `410 Gone`).
- **DOAJ (`DOAJ_API_KEY` optional publisher key):** Free CC0 search without a key; `DOAJ_API_KEY` is only needed for publisher CRUD operations (https://doaj.org/api/v4/docs).
- **OpenAIRE (`OPENAIRE_CLIENT_ID`, `OPENAIRE_CLIENT_SECRET`, `OPENAIRE_REFRESH_TOKEN`, `OPENAIRE_ACCESS_TOKEN` optional):** Free Graph v2 search at **60 req/hr** without auth; free registration at https://develop.openaire.eu/personal-info raises the quota to **7,200 req/hr**.
- **Zenodo (`ZENODO_ACCESS_TOKEN` optional):** Free 25/page; free personal token raises limit to 100/page at https://zenodo.org/account/settings/applications/tokens/new/.
- **PubMed / NCBI & PMC (`NCBI_EMAIL` / optional `NCBI_API_KEY`):** Free **3 req/s** without a key; free key raises rate limit to **10 req/s** at https://account.ncbi.nlm.nih.gov/settings/.
- **Semantic Scholar (`SEMANTIC_SCHOLAR_MODE=auto|public`):** Usable for free via the *public shared pool* (tight shared limits / prone to `429`), whereas dedicated key requests prioritize **institutional/organization emails**.
- **OpenCitations (`OPENCITATIONS_ACCESS_TOKEN` optional):** Free 180 req/min without a token; optional free token available via email at https://opencitations.net/accesstoken.

---

## 2. Free API Key (Personal Email Allowed — 3 Providers)
1. **CORE (`CORE_API_KEY` + `CORE_API_ENDPOINT`):** Limited unauthenticated access exists, while a **free personal key** at https://core.ac.uk/services/api provides **1,000 tokens/day + full-text access** (with paid institutional/VIP tiers). Branches: `works` (default) / `outputs`.
2. **NASA ADS / SciX (`NASA_ADS_API_KEY` + optional `NASA_ADS_BASE_URL`):** Register free at https://scixplorer.org/scixhelp/api-scix/ (**5,000 req/day** quota via `api.scixplorer.org`, or set `NASA_ADS_BASE_URL=adsabs` for the legacy mirror; do not confuse with `api.nasa.gov`).
3. **Scopus / Elsevier (`SCOPUS_API_KEY`):** A **Free Developer Key** at https://dev.elsevier.com/ grants `STANDARD` metadata search (20k req/7 days, max 25/req); full abstracts and ScienceDirect full-text require an institutional subscription/IP or `SCOPUS_INSTTOKEN`. The same key gives `journal_rank_lookup` its SJR, SNIP, and CiteScore values.

---

## 3. Freemium (Limited Free Tier & Paid Plans — 2 Providers)
1. **Google Scholar via SerpAPI (`SERPAPI_API_KEY`):** Free tier includes **250 searches/month** (250 req/hr; cached & error requests do not consume quota) at https://serpapi.com/; paid plans above quota. Supports `mcp/serpapi-mcp.json`.
2. **Springer Nature (`SPRINGER_API_KEY` + `SPRINGER_API_MODE`):** The **free Basic Plan** at https://dev.springernature.com/ provides **500 hits/day** (100/min) for both **Metadata API v2 (`meta`)** and **Open Access API (`openaccess`)**; **Premium Plan (10,000/day)**, **Full-Text TDM**, **Pharma API Bundle**, and **LifeScience Meta API Premium** require a special contract/license.

---

## 4. Keys Requiring or Prioritizing Institutional / Organization Email
1. **IEEE Xplore (`IEEE_API_KEY`):** Register at https://developer.ieee.org/ with an **organization email & URL** and application form (manual review **8 a.m.–5 p.m. ET, Mon–Fri**; *Chargeable Full-Text* requires sales rep coordination and a separate token). Supports `mcp/paper-search-mcp.json`.
2. **Semantic Scholar Dedicated Key (`SEMANTIC_SCHOLAR_API_KEY`):** Requesting a key via https://www.semanticscholar.org/product/api#api-key grants a dedicated **1 RPS** rate limit (`x-api-key`) and prioritizes academic/research, non-profit, and government institutions (without a key, keep `SEMANTIC_SCHOLAR_MODE=auto|public` on the shared `1,000 req/s` global pool).

---

## 5. Paid / Special License Only
- **Web of Science (`WOS_API_KEY`, `WOS_API_MODE`, `WOS_DATABASE_ID`) & InCites (Clarivate):** WoS Expanded (`expanded`, default; `WOS_DATABASE_ID` defaults to `WOK` for `expanded` and `WOS` for `starter`) & InCites require a paid Clarivate contract/license at https://developer.clarivate.com/apis/wos; `WOS_API_MODE=starter` supports the **WoS Starter API Free Trial (50 req/day)** at https://developer.clarivate.com/apis/wos-starter (`docs/providers/wos.md`).
- **Other Paid Branches:** `Crossref Metadata Plus`, `Springer Premium / TDM / Pharma / LifeScience Meta`, `IEEE Chargeable Full-Text`, `Scopus Complete / ScienceDirect Full-Text`, `SerpAPI Paid`.

---

## 6. Companion Modules & MCP Server Integration
- **Journal ranks (`journal_rank_lookup`):** ABDC, CORE/ICORE, and FNEGE need no key; Scopus metrics use `SCOPUS_API_KEY`. Set `SITAKA_JOURNAL_RANK_CACHE=0` to skip the local cache. `SITAKA_FNEGE_MIN_ENTRIES` (default `500`, `0` disables) rejects an incomplete FNEGE page.
- **SUPP.AI (`sitaka-research supp-ai`):** Free without a key via `https://supp.ai/api` (CC BY-NC 4.0 license), or set `SUPP_AI_DATA_DIR` in `.env` when using a local dataset snapshot (`20211020_01`).
- **Maktabah al-Shamela (`sitaka-research shamela`):** Free keyless access to 8,000+ classical Arabic & Islamic texts via the official read-only remote MCP (`https://mcp.shamela.ws`, override via optional `SHAMELA_MCP_URL`, template `mcp/shamela-mcp.json`).
- **MCP Servers:** **10 verified templates** are available in `mcp/`: `sitaka-mcp.json` (built-in unified 25-provider + SUPP.AI + Shamela + Setup Wizard MCP App stdio server via `sitaka-research mcp`), `pubmed-mcp.json` (`aeghnnsw/pubmed-mcp`), `arxiv-mcp.json` (`arxiv-mcp-server`), `paper-search-mcp.json` (`paper-search-mcp`), `serpapi-mcp.json` (`serpapi-mcp` Remote HTTP), `openalex-mcp.json` (`https://mcp.openalex.org/mcp` Remote HTTP + OAuth 2.1), `hal-mcp.json` (`https://api.archives-ouvertes.fr/mcp` official keyless CCSD Remote HTTP), `scix-mcp.json` (`npx scix-mcp` official ADS/SciX), `shamela-mcp.json` (`https://mcp.shamela.ws` official keyless Maktabah Shamela Remote HTTP), and `mendeley-mcp.json` (personal Mendeley library; log in once with `mendeley-auth login` using a free app from https://dev.mendeley.com/myapps.html, credentials stay in the system keyring and never in `.env`). For Antigravity users, a ready-to-deploy plugin bundle is also available in `mcp/antigravity-plugin/`. See [mcp/README.md](../mcp/README.md).
- **Runtime Update-Check Controls:** `sitaka-research doctor`, `sitaka-mcp`, and the Setup Wizard check GitHub Releases at most once every 24 hours (2s total timeout, 1h error backoff). Set `SITAKA_NO_UPDATE_CHECK=1` to disable the check completely; `SITAKA_UPDATE_CACHE_PATH` is honored only from the OS environment (never loaded from `.env`).
- **Custom Endpoints (`SITAKA_ALLOW_CUSTOM_ENDPOINTS=1`):** `NASA_ADS_BASE_URL` and `SHAMELA_MCP_URL` accept only their official hosts by default. Set this variable in the OS environment (never loaded from `.env`) to allow another public HTTPS mirror; local and private addresses stay blocked.
- **OpenAlex Bridge Controls (Antigravity):** `sitaka-research openalex-bridge` stores OAuth 2.1 tokens privately at `~/.sitaka/openalex_oauth.json` (override path via OS env `SITAKA_OPENALEX_OAUTH_PATH`; override upstream HTTPS endpoint via optional `OPENALEX_MCP_URL`, default `https://mcp.openalex.org/mcp`).
