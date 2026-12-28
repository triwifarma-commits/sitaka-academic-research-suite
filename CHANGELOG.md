# Changelog

All notable changes to **Sitaka Academic Research Suite** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **`/sitaka-extract` reads `.pptx`, `.epub`, and `.html`:** `process_paper.py` converts them to text with MarkItDown (`markitdown[pptx]==0.1.10`, loaded by `uv run` only), and `verify_provenance.py` checks quotes against them, reporting the slide number for `.pptx`. Files that cannot be read are now listed with a reason under `skipped` in `paper_manifest.json`.

### Fixed
- **`/sitaka-mendeley` hang:** `csl_cite.py` no longer hangs on an unclosed `[@key; ...]` citation group.
- **Link labels in `/sitaka-audit`:** Links are labelled by URL host, so a link that only contains `?ref=arxiv.org` is no longer labelled as arXiv.

### Security
- **API key masking:** Setup now shows saved keys as `****wxyz` instead of `abcd...wxyz`, and hides keys under 16 characters completely.

## [1.4.0] - 2026-12-27

### Added
- **`journal_rank_lookup` MCP tool:** Looks up journal and conference ranks in the official ABDC Journal Quality List, CORE journal ranks (2020), ICORE2026 conference ranks, and FNEGE 2025 (with a `SITAKA_FNEGE_MIN_ENTRIES=500` minimum-row guard) by exact ISSN, title, or acronym. It also returns SJR, SNIP, and CiteScore from Scopus (`SCOPUS_API_KEY`) with explicit `quartile_source: "CiteScore"` / `sjr_quartile: null` fields and reads user-supplied CSV lists. `/sitaka-cite` uses it to fill the `Quartile` column of its Markdown report. Official lists are cached for 30 days and Scopus lookups are cached per ISSN/title (30 days on hits, 7 days on misses, with stale fallback and `SITAKA_JOURNAL_RANK_CACHE=0` bypass).
- **Bundled SINTA ranks (`local_sinta`):** `journal_rank_lookup` now returns SINTA 1–6 ranks for 13,464 Indonesian journals, compiled from 14 accreditation decrees (2021–2026), with the decree number and expiry year per journal. A user's own `sinta.csv` replaces the bundled list.
- **Multi-ISSN lookup (`PaperRecord.issns` & `journal_rank_lookup(issns=...)`):** OpenAlex and Crossref records now preserve all print and online ISSNs so `journal_rank_lookup` matches online-only lists such as `local_sinta` without relaxing strict ISSN matching.

### Changed
- **Setup Wizard update banner & version header:** Moved the GitHub release update banner to the shell level (visible on every tab) with explicit `Installed` and `Will install` version labels, and added a compact installed version tag (`vX.Y.Z`) next to the header title.
- **Step 4 AI app & MCP layout:** Labeled auto-detected AI hosts as `Detected`, unified `openalex-mcp` and `mendeley-mcp` in a full-width 1-column `Needs Login / Auth` group with matching `.auth-inline` status and disclosure anatomy, and moved Mendeley Login inline inside the `mendeley-mcp` card (removing the detached bottom card and grid-jump expansion).
- **Mendeley Setup Wizard login:** Replaced the automatic browser-launch login button with a live, copy-ready one-liner terminal command passing `MENDELEY_CLIENT_ID` and `MENDELEY_CLIENT_SECRET` via environment variables with portable home-directory paths (`$env:USERPROFILE` in PowerShell default on Windows, `%USERPROFILE%` in CMD toggle, `$HOME` on POSIX), plus one-click `Install mendeley-mcp` and `Check Login Status` actions.
- **`/sitaka-cite` search order:** Searches `openalex` alone first, with specialist providers and `crossref` as fallbacks, runs `verify_doi` on every cited DOI, and adds a `FILTERED` row to the reconciliation funnel. Local SINTA ranks (`local_sinta`) now appear beside the quartile.

### Fixed
- **Setup Wizard `Select All`:** Included all 10 MCP servers when clicking `Select All` (backend still safely skips duplicate `mendeley` entries per host), while `Select All Ready` selects the 8 servers in `Ready to Setup`.
- **MCP `Apply Setup` timeout (`-32001`):** Added idempotent fast-paths in `install_pubmed_mcp()` and `install_mendeley_mcp()` to skip redundant `git fetch` / `pip install` when already at the pinned version, and increased `callServerTool` timeout to `180s` for first-time installs.
- **OpenAlex multi-host status pills:** Split the Step 4 `openalex-mcp` status badge into `Antigravity bridge saved` and `Other apps: sign in` when Antigravity's bridge is authenticated alongside other selected hosts.

### Security
- **Setup Wizard & redaction hardening:** Replaced hardcoded Windows browser directory paths in `setup_gui.py` with stdlib `winreg` (`App Paths`) lookup, replaced Windows PowerShell/`WScript.Shell` Desktop directory and shortcut calls in `setup_core.py` with stdlib `winreg` (`User Shell Folders`) plus a plain-text `.cmd` launcher, updated CLI `uv` install hints to package-manager commands, and refactored secret-redaction regex literals in `config.py` and `skills/sitaka-audit/scripts/lookup_refs.py` into short joined segments.

### Removed
- **Root shell/PowerShell installer scripts (`install.ps1`, `install.sh`):** Removed both scripts in favor of direct `uv tool install` + `sitaka-research setup` (with `winget`/`brew`/`pipx` guidance for installing `uv` and manual SHA-256 verification documented in `SECURITY.md`), eliminating remote pipe-to-shell scripts and Windows `ExecutionPolicy` friction.

## [1.3.1] - 2026-12-23

### Added
- **OpenAlex POST-only MCP bridge (`sitaka-research openalex-bridge`):** Built-in async stdio proxy (`serve`, `login`, `status`, `logout`) with OAuth 2.1 PKCE, dynamic client registration, and automatic token refresh so Antigravity connects to `https://mcp.openalex.org/mcp` without hitting the upstream `GET /mcp` empty SSE stream bug (`ourresearch/openalex-mcp-server#3`).

### Changed
- **Stage 4 Antigravity setup for `openalex-mcp`:** Automatically routes `openalex-mcp` through `sitaka-research openalex-bridge` on Antigravity (and updates Setup Wizard sign-in instructions) while keeping direct remote Streamable HTTP for all other AI hosts.

### Fixed
- **Standalone Setup Wizard cookie parsing:** Added a fallback parser for `sitaka_sid` so unrelated `127.0.0.1` cookies containing bracket characters (e.g., `bad[key]=1`) no longer break session validation.
- **OpenAlex bridge token & logout hardening:** Create OAuth token temp files atomically with `0600` permissions on POSIX (`os.open`) and allow `sitaka-research openalex-bridge logout` to clear tokens without depending on `OPENALEX_MCP_URL` validation.
- **Source distribution assets:** Include `docs/assets/*.svg` in `MANIFEST.in` so sdist test suites have full banner asset parity.

## [1.3.0] - 2026-12-22

### Added
- **Release notification:** `sitaka-research doctor`, the `doctor` MCP tool, and the Setup Wizard Overview report a newer GitHub release with its notes and upgrade command. The check runs at most once every 24 hours, waits at most 2 seconds, and sends only the installed version. Set `SITAKA_NO_UPDATE_CHECK=1` to turn it off.

### Changed
- **Mode K (`/sitaka-mendeley`):** Promoted `/sitaka-mendeley` into the main Core Academic Modes table (11 modes A–K) and added the 11th MCP workflow prompt `sitaka_mendeley`.
- **MCP prompt rename (`sitaka_export` → `sitaka_word`):** Mode H MCP prompt now matches `/sitaka-word` in `prompts/list`. Legacy `prompts/get` and `completion/complete` calls to `sitaka_export` remain supported via an internal alias.
- **Docs:** Synced the README, guides, MCP docs, and banners with the 11 modes, 11 MCP prompts, and 8 app-only wizard tools. Documented `SITAKA_ALLOW_CUSTOM_ENDPOINTS`, the uninstall steps, and `1.2.x` security support.
- **Third-party notices:** Listed every package bundled in `setup_wizard.html` (`@modelcontextprotocol/sdk`, `zod`, and `zod-to-json-schema` were missing).

### Fixed
- **Setup Wizard bundle:** Rebuilt `setup_wizard.html` so it matches a clean `npm ci` build, which the CI UI check requires. Wizard behavior is unchanged.
- **`/sitaka-audit` reference:** Fixed two broken links to the web search guide.

## [1.2.0] - 2026-12-21

### Added
- **`/sitaka-mendeley` Companion Skill (12th skill):** CSL rendering of `[@key]` markers from `.bib`, `.ris`, or CSL-JSON with 8 bundled styles, *Ibid./Op. cit.* notes, optional Mendeley Desktop (Cite-O-Matic) fields via `--word-field csl`, and a strict verification gate.
- **`mendeley-mcp` Template (10th MCP):** Setup installs `mendeley-mcp==0.9.0` into an isolated venv, skips apps that already run Mendeley under another name, and keeps the OAuth login as a separate user step.
- **MCP Readiness in Setup:** Step 4 groups every MCP server as Ready, Needs API Key, Needs Login, or Needs Helper Tool, says what is missing, shows where it is already installed, and adds `Select All Ready`.
- **MCP Uninstall:** `sitaka-research setup --uninstall --mcp <ids> --platforms <hosts>` and the wizard's Uninstall section preview and then remove only the selected entries, with a timestamped config backup. `--remove-venv` also deletes the isolated `pubmed-mcp` / `mendeley-mcp` environment. Saved Mendeley logins are never deleted.
- **Mendeley login in the wizard:** Step 4 takes the Client ID and Client Secret, opens the browser approval, and reports the result. The secret goes only to the `mendeley-auth` helper and is never written to `.env` or logs. `openalex-mcp` gets per-app sign-in steps.
- **RIS Output:** `format_ris()` and the `ris` style in the `format_citations` MCP tool.

### Fixed
- **`/sitaka-word` verification gate:** Preset covers, TOC pages, back matter, heading numbers, caption and callout labels, and HTML comments no longer count as manuscript content, so valid drafts pass all 10 presets. An author block no longer widens the word tolerance.
- **`/sitaka-word` RTL layout:** Arabic TOC/LOT/LOF pages and table/figure captions now carry RTL direction.

- **`/sitaka-word` bibliography:** Book presets no longer append an empty bibliography page when the draft has its own, and Arabic bibliography headings (`المصادر والمراجع`, `المراجع`, `المصادر`, with `قائمة` or `ثبت`) get the hanging indent.

### Changed
- **Zero-overlap skills:** Skills hand work to each other instead of running each other's scripts. `/sitaka-audit` gets PDFs and completeness labels from `/sitaka-extract`, `/sitaka-publish` sends prose scoring to `/sitaka-polish` and DOI checks to `/sitaka-doi` or `/sitaka-audit`, and every non-APA citation style goes to `/sitaka-mendeley`.
- **Setup Wizard redesign:** All six tabs use one calmer layout, with API key forms, file paths, JSON, and long instructions behind disclosures.
- **Setup Stage 4 numbering:** `--mcp 10` now selects `mendeley-mcp`; use `11` or `all` for every server.
- **Mode G (`/sitaka-publish`) 3-Gate Refactor & Pre-Flight Diagnostics:**
  - Refactored `skills/sitaka-publish/SKILL.md` into a 3-gate workflow: Gate 1 (`Target & Guideline Lock`), Gate 2 (`Compliance, Pre-Flight Hygiene & Mock Review`), and Gate 3 (`Venue-Specific Submission Pack` + optional rebuttal).
  - Added stdlib-only `skills/sitaka-publish/scripts/manuscript_stats.py` for dual word/character counts, `[^N]` footnote parity, prose em/en dashes, reference recency & heuristic venue flags, and blinding-leak detection.
  - Extended `references/peer_review_rubric.md` (Section 0 Pre-Flight Hygiene Checklist) and `references/submission_and_rebuttal_templates.md` (Section A2 Upload Profile & Official Forms).
- **Mode J (`/sitaka-extract`) Hardening & Lean Outputs:**
  - Added stdlib-only `skills/sitaka-extract/scripts/academic_helper.py` with `check` (`full_text` / `preview_suspected` / `scanned_or_ocr_needed`), `clean` (PDF invisible-artifact sanitization, paragraph reflow, YAML frontmatter → `artikel_bersih.md`), and `find` (cross-line verbatim quote lookup skipping YAML).
  - Updated `skills/sitaka-extract/SKILL.md` with `<SKILL_DIR>` portable paths, `--input_json_path` guidance, `daftar-pustaka.md` shortcut, and lean on-demand deliverables (`artikel_bersih.md` default, `matriks_kutipan.md` on request, JSON/CSV/XLSX optional).
  - Synced Mode J handoffs across `sitaka`, `sitaka-research`, `sitaka-write`, `sitaka-audit`, `README.md`, `SKILL.md`, `docs/ARCHITECTURE.md`, and `docs/SKILLS_GUIDE.md`.

### Migration Notes
- **`/sitaka-export` → `/sitaka-word`:** Mode H is renamed from `/sitaka-export` to `/sitaka-word` with native `word/footnotes.xml` footnotes, 10 academic/book/RTL presets, and a strict post-export verification gate (`diff=0`). Update any saved prompts, aliases, or scripts referencing `/sitaka-export`.
- **Setup `--mcp` numbering:** `--mcp 10` now selects `mendeley-mcp`. Use `--mcp 11` or `--mcp all` to install every MCP server.
- **No cross-skill script calls:** All 12 skills are now decoupled with zero cross-skill script execution. Use the documented skill handoffs instead of invoking another skill's `scripts/` directly.
- **Existing `mendeley` MCP entries:** Setup detects existing Mendeley server entries across JSON, Codex TOML, and Hermes YAML configs and skips installing a duplicate `mendeley-mcp` entry alongside an older `mendeley` configuration.

## [1.1.0] - 2026-12-16

### Added
- **25-Provider Modular Engine:** Unified async search router, DOI deduplicator, exact identifier resolver (DOI/PMID/PMCID/arXiv), and APA/Chicago/BibTeX citation formatting across 25 scholarly databases.
- **SUPP.AI & Maktabah al-Shamela Modules:** Hybrid live/offline SUPP.AI biomedical supplement–drug interaction lookup and read-only remote MCP client for Maktabah al-Shamela.
- **11 Sitaka Command Skills (Modes A–J):** Dedicated router and workflow skills covering literature search, drafting citations, DOI verification, gap analysis, academic drafting, bilingual prose polish, journal publishing, lossless DOCX export, bibliography audit, and dataset extraction.
- **Bundled Sitaka GSD Suite:** 27 workflows, 12 methodology skills, and 5 subagent specs consolidated under `gsd/`.
- **Zero-Dep MCP Server & Setup Wizard:** Built-in MCP `2025-06-18` stdio server, MCP prompts (`SITAKA_DISABLE_MCP_PROMPTS` opt-out), interactive 4-stage CLI & standalone desktop GUI Setup Wizard, and Antigravity plugin bundle.
- **1-Line Cross-OS Installers:** `install.ps1` and `install.sh` with `uv` bootstrap, release-tag defaults (`v1.1.0`), and optional `-Sha256` / `--sha256` archive verification.
- **Packaging, Tests & CI:** Wheel asset bundling, comprehensive unit/hardening/packaging/MCP parity tests, multi-OS GitHub Actions CI (`ubuntu`, `windows`, `macos`), `pip-audit`, `npm audit`, and `.pre-commit-config.yaml`.
- **Open-Source Community Files:** Added `SECURITY.md`, `CHANGELOG.md`, and README badges.

### Security
- Hardened `SEC-001` through `SEC-010`, including `.env` trust boundaries, GUI local authentication, secret redaction, supply-chain version pinning for MCP templates and GitHub Actions (Node 24 releases), and static secret checks in CI.

## [1.0.0] - 2026-12-10

### Added
- Initial release of Sitaka Academic Research Suite with core 25-provider academic research architecture.
