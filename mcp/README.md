# MCP Server Templates — Sitaka Academic Research Suite

This directory provides verified Model Context Protocol (MCP) server templates for **Antigravity**, **Hermes**, **Claude Code**, **Codex**, **Cursor**, **Windsurf**, **Gemini CLI**, **OpenCode**, and **GitHub Copilot** (plus any other stdio/HTTP MCP client such as Claude Desktop, Zed, Continue, or Cline).

| File | MCP Server | Transport / Install | Provider Coverage | Env Variable(s) | Prerequisites |
|---|---|---|---|---|---|
| `sitaka-mcp.json` | `sitaka-mcp` *(built-in)* | Local async stdio (`sitaka-research mcp`, MCP `2025-06-18`, zero extra dependencies) | **All 25 academic providers + SUPP.AI + Shamela + DOI/ID Verification + Citations** (11 model-visible + 8 app-only tools, 4 read-only resources/templates, 11 prompts + completions + logging) | Uses `.env` automatically via `load_env()` | Python 3.10+ |
| `pubmed-mcp.json` | `aeghnnsw/pubmed-mcp` | Local stdio via isolated venv (`~/.sitaka/mcp-servers/pubmed-mcp`, pinned commit `2854013`, `mcp<2`) | PubMed / NCBI & PMC (OA PDF) | `NCBI_EMAIL`, `NCBI_API_KEY` *(optional, 10 req/s; 3 req/s free without key)* | `git`, Python 3.10+ |
| `arxiv-mcp.json` | `arxiv-mcp-server` | `uvx arxiv-mcp-server==0.8.2` stdio (absolute `--storage-path`, PyPI `0.8.2`) | arXiv (search + PDF download/read) | *(free, no key)* | `uv`/`uvx`, **Python 3.11+** |
| `paper-search-mcp.json` | `paper-search-mcp` | `uvx --with "mcp<2" paper-search-mcp==0.1.4` stdio (PyPI `0.1.4`) | arXiv, PubMed, bioRxiv, medRxiv, Semantic Scholar, Crossref, CORE, IEEE | `SEMANTIC_SCHOLAR_API_KEY`, `CORE_API_KEY`, `IEEE_API_KEY` *(optional)* | `uv`/`uvx` |
| `serpapi-mcp.json` | `serpapi-mcp` | Remote Streamable HTTP (official SerpAPI) | Google Scholar via SerpAPI | `SERPAPI_API_KEY` | SerpAPI account (250 free/month) |
| `openalex-mcp.json` | `openalex-mcp` | Remote Streamable HTTP + OAuth 2.1 (official OpenAlex) | OpenAlex (`https://mcp.openalex.org/mcp`) | OpenAlex OAuth 2.1 *(free \$1/day or pay-as-you-go)* | OAuth 2.1-capable MCP client |
| `hal-mcp.json` | `hal-mcp` | Remote Streamable HTTP (official CCSD HAL) | HAL Open Science (`https://api.archives-ouvertes.fr/mcp`) | *(free, no auth)* | Remote HTTP MCP client |
| `scix-mcp.json` | `scix-mcp` | `npx -y scix-mcp@1.1.0` stdio (official ADS/SciX, npm `1.1.0`) | NASA ADS / SciX | `SCIX_API_TOKEN` *(mapped from `NASA_ADS_API_KEY`)* | Node.js (`npx`) |
| `shamela-mcp.json` | `shamela-mcp` | Remote Streamable HTTP (official Maktabah Shamela) | Maktabah al-Shamela (`https://mcp.shamela.ws` — 8,000+ classical Arabic & Islamic texts) | *(free, no auth)* | Remote HTTP MCP client |
| `mendeley-mcp.json` | `mendeley-mcp` | Local stdio (isolated venv, `mendeley-mcp==0.9.0`, `mcp>=2`) | Personal Mendeley library (20 tools) | *(OAuth login via `mendeley-auth login`; not stored in `.env`)* | Python 3.10+, free Mendeley developer app |

## Built-in `sitaka-mcp` Capabilities (MCP `2025-06-18`)

Run `sitaka-research mcp` (or configure `mcp/sitaka-mcp.json` via Stage 4 of `sitaka-research setup`) to start the concurrent async JSON-RPC 2.0 stdio server (supports `2025-06-18`, `2025-03-26`, `2024-11-05`, `notifications/cancelled`, `_meta.progressToken` progress updates across all remote tools, `logging/setLevel`, stdout isolation, live `.env` reload on disk changes, duplicate in-flight request ID rejection, tool `annotations`, and `outputSchema` with compliant error payloads).

### Tools (11 Model-Visible + 8 App-Only Setup Wizard Tools)
- `search_papers(query, limit=5, providers=None, tier=None, year_from=None, year_to=None, open_access_only=False, sort_by="relevance", compact=True, include_abstracts=True)` — Concurrent search across 25 providers with non-destructive deduplication, Phase-2 DOI enrichment (Unpaywall + OpenCitations), filtering/sorting, and compact LLM-friendly output.
- `verify_doi(doi, expected_title=None, expected_author=None, expected_year=None, include_citations=True, verbose=False)` — Exact registry verification (Crossref, OpenAlex, DataCite, Unpaywall, OpenCitations) returning a compact Metadata Integrity Card (`VERIFIED`/`PARTIAL`/`UNVERIFIED`/`RETRACTED`/`METADATA_MISMATCH`), `retraction_source`, live OA PDF reachability probe (`oa_pdf_probe`), lean `sources_checked` summary (full `provider_summary` when `verbose=True`), and APA 7th/Chicago 17th/BibTeX/RIS citations.
- `resolve_identifier(identifier, id_type="auto", include_citations=True)` — Exact resolution for DOI, PMID, PMCID, or arXiv IDs with cross-provider metadata merge and citation output.
- `format_citations(paper, styles=None)` — Pure deterministic zero-hallucination formatter generating APA 7th, Chicago 17th, BibTeX, and RIS plus a `missing_fields` audit list.
- `list_providers(tier=None, status=None, access_model=None)` — Status, access model, credentials, and MCP support across all 25 providers.
- `doctor()` — Loaded `.env` path, active branch/tier modes, SUPP.AI mode, missing credentials, runtime versions, CLI tools (`uv`, `uvx`, `git`, `npx`), and optional cached `update` release notice (`SITAKA_NO_UPDATE_CHECK=1` to disable).
- `supp_ai_lookup(agent, with_agent=None, limit=10, online=False)` — Supplement-drug interactions and clinical evidence via SUPP.AI (uses `SUPP_AI_DATA_DIR` when configured in the environment or free live REST API).
- `journal_rank_lookup(name=None, issn=None, issns=None)` — Journal and conference ranks from the official ABDC, CORE/ICORE, and FNEGE lists (exact ISSN, title, or acronym match; cached for 30 days; FNEGE minimum-row guard `SITAKA_FNEGE_MIN_ENTRIES=500`, set `0` to disable), plus SJR, SNIP, CiteScore, and CiteScore quartiles (`quartile_source: "CiteScore"`, `sjr_quartile: null`) from Scopus when `SCOPUS_API_KEY` is set (cached in `~/.cache/sitaka-research/journal_ranks_scopus.json` for 30 days on hits / 7 days on misses; set `SITAKA_JOURNAL_RANK_CACHE=0` to force fresh lookups). For lists that need a login (AJG, FT50), save your own CSV such as `~/.config/sitaka-research/journal_ranks/ajg.csv` with the columns `title,issn,rank,edition`; write each ISSN with its hyphen. SINTA ranks 1–6 ship with the package (`local_sinta`, compiled from the 2021–2026 accreditation decrees, with `decree` and `valid_until` per journal); your own `sinta.csv` in that folder replaces them.
- `shamela_search(keywords, difficulty="medium", author_queries=None, book_queries=None, category_ids=None, cursor=None)` — Search 8,000+ classical Arabic & Islamic texts via official Maktabah Shamela MCP with verbatim evidence and verified page links.
- `shamela_open(book_id, page_id, max_chars=None, cursor=None)` — Open a specific Maktabah Shamela book page with its canonical `https://shamela.ws/book/{book_id}/{page_id}` citation link.
- `open_setup_wizard(initial_stage=None)` — Opens the interactive **Sitaka Setup Wizard MCP App** (`ui://sitaka/setup-wizard.html`, Antigravity `aux_pane` & `global` sidebar entrypoints + inline view). Backed by 8 app-only tools (`visibility: ["app"]`): `setup_wizard_get_state()`, `setup_wizard_save_email()`, `setup_wizard_test_key()`, `setup_wizard_save_env()`, `setup_wizard_preview_mcp()`, `setup_wizard_apply_mcp()`, `setup_wizard_uninstall_mcp()`, `setup_wizard_mendeley_login()`.

### Read-Only Resources
- `sitaka://providers` — Live JSON catalog of all 25 providers.
- `sitaka://providers/{provider_id}` — Detailed specification, live status, and provider documentation markdown.
- `sitaka://config/status` — Live environment diagnostics JSON (`doctor` payload).
- `ui://sitaka/setup-wizard.html` — Self-contained MCP App HTML bundle (`text/html;profile=mcp-app`) for the interactive Setup Wizard (override path via `SITAKA_SETUP_APP_HTML` for live UI iteration).

### Prompts (11 — Sitaka Modes A–K)
- `sitaka_research` — Mode A: Master Literature Research (`topic`, optional `tier`, `year_from`, `language`, `providers`).
- `sitaka_cite` — Mode B: Draft Citation Assistant (`draft`, optional `citation_style`, `language`).
- `sitaka_doi` — Mode C: DOI Verification & Integrity Card (`doi`, optional `expected_title`, `expected_author`, `expected_year`).
- `sitaka_gap` — Mode D: Research Gap Analysis & Deep Revision (`focus`, optional `mode`).
- `sitaka_write` — Mode E: Academic Drafting & Research Design (`topic`, optional `format`, `citation_style`, `language`).
- `sitaka_polish` — Mode F: Bilingual Prose Polish & Anti-AI-Slop Audit (`text`, optional `language`, `strictness`).
- `sitaka_publish` — Mode G: Journal Targeting, Peer-Review & Rebuttal (`manuscript_summary`, optional `venue_tier`, `stage`).
- `sitaka_word` — Mode H: Manuscript Compilation & Lossless DOCX Export (`source_path`, optional `citation_style`, `paper_size`; legacy alias: `sitaka_export`).
- `sitaka_audit` — Mode I: Bibliography Audit & Claim Fact-Checking (`source_path` PDF/MD/DOCX or 1-DOI fast-path to `/sitaka-doi`, Parallel DOI Sweep, `M02` Shamela attribution check, 2-layer output, optional `audit_scope`).
- `sitaka_extract` — Mode J: Full-Text Acquisition, PDF Decomposition & Dataset Curation (`target`, optional `stage`, `output_format`).
- `sitaka_mendeley` — Mode K: Mendeley Library & CSL Citations (`source_path`, optional `style`, `word_field`).
- **Optional — Hide MCP Prompts (`SITAKA_DISABLE_MCP_PROMPTS=1`):** On platforms that already install Sitaka Agent Skills (`/sitaka-*`), set `"env": { "SITAKA_DISABLE_MCP_PROMPTS": "1" }` on the `sitaka-mcp` server entry to avoid duplicate `mcp:sitaka-mcp:*` slash commands. All tools and resources remain active while the `prompts` capability is omitted (`prompts/list` returns `[]`).

### Completions (`completion/complete`)
- `ref/resource` (`sitaka://providers/{provider_id}`): auto-completes `provider_id` across all 25 academic providers.
- `ref/prompt`: auto-completes enum arguments (`tier`, `citation_style`, `language`, `mode`, `format`, `strictness`, `venue_tier`, `stage`, `paper_size`, `audit_scope`, `output_format`, `style`, `word_field`) and comma-separated `providers` for `sitaka_research`.

## Configuration Notes

1. **Automated Setup (Recommended):** Run `sitaka-research setup` and select **Stage 4 (MCP Auto-Setup)**. Add `--dry-run` (e.g., `sitaka-research setup --stage 4 --mcp all --platforms antigravity --dry-run`) to preview redacted host configs without modifying any files or invoking external CLIs. `--mcp` takes server names or menu numbers (`10` = `mendeley-mcp`; `11` or `all` = every server). The wizard:
   - **Uninstall:** `sitaka-research setup --uninstall --mcp mendeley-mcp --platforms antigravity` removes only those entries after backing up the config (`*.bak.<timestamp>`). Hermes and Codex get a ready-made `mcp remove` command instead. Add `--remove-venv` to delete the isolated `pubmed-mcp` / `mendeley-mcp` environment too. Mendeley credentials stay until you run `mendeley-auth logout` yourself.
   - Loads and renders server entries directly from `mcp/*.json` templates (omitting empty `env` objects when optional keys are unset).
   - Resolves `sitaka-mcp` directly to the repository `.venv` Python (`-m sitaka_research.cli mcp`, falling back to `sys.executable`) so it works without global `PATH` registration.
   - Clones `https://github.com/aeghnnsw/pubmed-mcp.git` to `~/.sitaka/mcp-servers/pubmed-mcp` inside an isolated venv (`mcp<2`).
   - Installs `mendeley-mcp==0.9.0` into its own venv at `~/.sitaka/mcp-servers/mendeley-mcp`. Setup never logs in by itself: you start the browser login yourself from the terminal wizard prompt or from the **Mendeley Login** form in Step 4 of the GUI. The Client Secret goes only to the login helper, never to `.env`. See the [login guide](../skills/sitaka-mendeley/references/mendeley_mcp_guide.md).
   - Creates the absolute arXiv storage directory (`~/.sitaka/arxiv_papers`).
   - Uses native CLIs (`hermes mcp add`, `claude mcp add -s user`, `codex mcp add`) when available, or performs atomic JSON merge with `*.bak.<timestamp>` backups for Antigravity (`~/.gemini/config/mcp_config.json`), Claude (`~/.claude.json`), Cursor (`~/.cursor/mcp.json`), Windsurf (`~/.codeium/windsurf/mcp_config.json`), Gemini CLI (`~/.gemini/settings.json`), OpenCode (`~/.config/opencode/opencode.json`), and GitHub Copilot (`~/.copilot/mcp-config.json`).
2. **`serpapi-mcp` Remote Streamable HTTP:**
   - **Antigravity (`mcp/serpapi-mcp.json`):** uses header-based auth (`serverUrl: "https://mcp.serpapi.com/mcp"` with `"headers": { "Authorization": "Bearer ${SERPAPI_API_KEY}" }`) — the API key is never embedded in the URL path.
   - **Hermes / Claude Code / Codex / Cursor / Windsurf / Gemini CLI / OpenCode / GitHub Copilot:** Stage 4 automatically configures header-based auth (`https://mcp.serpapi.com/mcp` with `Authorization: Bearer ${SERPAPI_API_KEY}`):
     ```json
     {
       "mcpServers": {
         "serpapi-mcp": {
           "type": "http",
           "url": "https://mcp.serpapi.com/mcp",
           "headers": {
             "Authorization": "Bearer ${SERPAPI_API_KEY}"
           }
         }
       }
     }
     ```
3. **`paper-search-mcp`:** Does not use `CROSSREF_MAILTO` — pass `SEMANTIC_SCHOLAR_API_KEY`, `CORE_API_KEY`, and `IEEE_API_KEY` as needed.
4. **Live Verification Summary:**
   - `hal-mcp` (`https://api.archives-ouvertes.fr/mcp`) responds `HTTP 200` (`text/event-stream`) on `initialize` without auth.
   - `serpapi-mcp` (`https://mcp.serpapi.com/mcp`) responds `HTTP 200` (`application/json`) on `initialize` with `Bearer` auth.
   - `openalex-mcp` (`https://mcp.openalex.org/mcp`) responds `HTTP 401` when unauthenticated (requires OAuth 2.1 login). For **Antigravity**, Stage 4 automatically routes `openalex-mcp` through `sitaka-research openalex-bridge` (POST-only stdio proxy) to work around [ourresearch/openalex-mcp-server#3](https://github.com/ourresearch/openalex-mcp-server/issues/3); run `sitaka-research openalex-bridge login` once, then restart `openalex-mcp` in Antigravity. Other hosts keep direct remote HTTP.
   - `scix-mcp` is published on npm (`1.1.0`) and verified live via `npx -y scix-mcp@1.1.0` (`initialize` + `tools/list`, 22 tools).
   - `arxiv-mcp-server` (`0.8.2`) is verified live via `uvx arxiv-mcp-server==0.8.2 --storage-path <dir>` (`initialize` + `tools/list`, 19 tools).
   - `paper-search-mcp` (`0.1.4`) is verified live via `uvx --with mcp<2 paper-search-mcp==0.1.4` (`initialize` + `tools/list`, 60 tools).
   - `pubmed-mcp` (pinned commit `2854013`) is verified live via isolated venv install + `server.py` (`initialize` + `tools/list`, 4 tools).
   - `shamela-mcp` (`https://mcp.shamela.ws`) responds `HTTP 200` (`application/json`) on stateless `initialize` and `tools/list` (`shamela_find`, `shamela_find_scoped`, `shamela_open`, `shamela_open_many`) without auth.
5. **Host `${VAR}` Environment Interpolation (SEC-004):**
   - **Claude Code (`~/.claude.json` / `.mcp.json`):** natively expands `${VAR}` and `${VAR:-default}` from the OS environment; Stage 4 automatically bypasses `claude mcp add` argv when live secrets are present and merges directly into `~/.claude.json`.
   - **Hermes (`~/.hermes/config.yaml`):** natively expands `${VAR}` and `${env:VAR}` from `~/.hermes/.env` or the OS environment.
   - **Codex (`~/.codex/config.toml`):** does **not** interpolate `${VAR}` strings in TOML. Either replace `${VAR}` placeholders manually, or export the variables in your shell (`export` on POSIX / `setx` on Windows) and use Codex's native delegation keys (`bearer_token_env_var = "SERPAPI_API_KEY"` for `serpapi-mcp`, and `env_vars = ["SCIX_API_TOKEN", ...]` for stdio servers).
6. **Restart Agent:** Restart your AI agent/IDE after adding or modifying MCP servers so tool lists reload.

## Antigravity Plugin Packaging (`mcp/antigravity-plugin/`)

To install `sitaka-mcp`, its interactive **Sitaka Setup Wizard MCP App** (`aux_pane` + `global` entrypoints), and bundled skills as a single toggleable Antigravity plugin (`~/.gemini/config/plugins/sitaka/`), use the ready-to-deploy bundle in [`mcp/antigravity-plugin/`](antigravity-plugin/README.md):
- `plugin.json` — Antigravity plugin manifest (`name`, `displayName`, `description`, `logo`, 3 `suggestedPrompts`).
- `mcp_config.json` — Standard Antigravity plugin MCP server config (supports `${PLUGIN_ROOT}` and `${PLUGIN_DATA}`).
- `assets/logo.svg` — Vector plugin icon.
- **Note:** Avoid registering `sitaka-mcp` in both `~/.gemini/config/mcp_config.json` and `~/.gemini/config/plugins/sitaka/mcp_config.json` simultaneously (Antigravity namespaces plugin servers as `<plugin>_<server>`).
