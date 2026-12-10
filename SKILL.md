---
name: sitaka-academic-research-suite
description: Unified 25-provider academic research engine + SUPP.AI biomedical module & Sitaka GSD workflow suite for AI agents (Antigravity, Hermes, Claude Code/Codex, CLI). Search scholarly databases, verify DOIs, inspect supplement-drug interactions, and orchestrate research workflows with zero-hallucination citations.
---

# Sitaka Academic Research Suite

Skill terpadu untuk pencarian literatur ilmiah lintas **25 provider akademik** + modul interaksi suplemen–obat **SUPP.AI** + bundel **27 GSD workflows, 12 skills, dan 5 agents** milik Sitaka.

## Quick Commands

```bash
# Cek status 25 provider & API Key yang belum terisi
sitaka-research doctor

# Lihat tabel lengkap 25 provider + link pendaftaran API Key
sitaka-research list-providers

# Cari paper lintas semua provider aktif
sitaka-research search "large language model hallucination" --limit 5

# Cari di provider tertentu dengan output JSON
sitaka-research search "islamic finance fintech" --providers openalex crossref arxiv --json

# Cek interaksi suplemen-obat via SUPP.AI (live REST API atau SUPP_AI_DATA_DIR lokal)
sitaka-research supp-ai "ginkgo" --with "warfarin" --json
```

## Setup & Onboarding API Key

Jika user baru menginstal skill ini dan beberapa provider berstatus `NEEDS_API_KEY`:
1. Jalankan `python scripts/setup_wizard.py` untuk mengisi `.env` secara interaktif.
2. Atau arahkan user membaca `docs/API_KEYS_GUIDE.md` untuk link pendaftaran resmi tiap provider.

## Bundled Sitaka GSD & MCP Assets
- `workflows/` — 27 workflow GSD (`plan.md`, `execute.md`, `verify.md`, `research-phase.md`, `sprint.md`, dll.)
- `skills/` — 12 skill GSD (`codebase-mapper`, `planner`, `executor`, `verifier`, `debugger`, dll.)
- `agents/` — 5 profil agent GSD (`gsd-planner`, `gsd-executor`, `gsd-researcher`, `gsd-debugger`, `gsd-verifier`)
- `mcp/` — Template MCP server siap pakai (`pubmed-mcp.json`, `arxiv-mcp.json`, `paper-search-mcp.json`, `serpapi-mcp.json`) untuk AI Agent
