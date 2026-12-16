# Changelog

All notable changes to **Sitaka Academic Research Suite** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
