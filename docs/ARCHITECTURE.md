# Arsitektur — Sitaka Academic Research Suite

## 1. Lapisan Utama
1. **Agent Interface Layer (`SKILL.md`, `workflows/`, `skills/`, `agents/`, `mcp/`)**
   - Menyediakan manifest standar untuk Antigravity, Hermes, Claude Code, dan Codex.
   - Membundel 27 workflow GSD, 12 skill GSD, 5 agent GSD, serta 4 template MCP (`pubmed-mcp`, `arxiv-mcp`, `paper-search-mcp`, `serpapi-mcp`).
2. **Configuration & Onboarding Layer (`.env.example`, `config.py`, `scripts/setup_wizard.py`)**
   - Mengelompokkan 25 provider ke dalam model akses nyata: `free_no_key`, `free_personal_key`, `freemium_key`, `institutional_email_key`, dan `paid_only`.
   - Wizard 4-Stage memvalidasi email/key dengan 3-state live ping (`VALID`, `INVALID`, `UNVERIFIED`) dan mengotomatiskan setup MCP.
3. **Two-Phase Async Search Engine (`src/sitaka_research/providers/`)**
   - **Phase 1 (Parallel Keyword Search):** Menjalankan hingga 23 search provider secara konkuren via `asyncio.gather` dan `httpx.AsyncClient`.
   - **Degradasi Aman (`BaseProvider.safe_search`):**
     - `skipped_missing_key` bila kredensial belum terisi atau mode global `SITAKA_TIER_MODE=free`.
     - `blocked` bila endpoint publik memasang gerbang anti-bot HTML (mis. DBLP HTTP 202 Anubis), tanpa bypass dan tanpa crash.
   - **Phase 2A & 2B (Parallel DOI Enrichers):**
     - **Unpaywall (`/v2/<doi>`):** memperkaya `pdf_url` & `open_access` pada hasil Phase 1 yang belum memiliki link PDF.
     - **OpenCitations (`/index/v2/citation-count/doi:<doi>`):** memperkaya `citations` pada hasil Phase 1 yang belum memiliki jumlah sitasi.
4. **Normalization & Deduplication (`models.py`, `registry.deduplicate_papers`)**
   - Seluruh respons JSON/XML dari 25 provider dinormalisasi ke `PaperRecord` dan dideduplikasi berdasarkan **normalized DOI**, lalu **normalized title**.
5. **Biomedical Interaction Module (`supp_ai.py`, `sitaka-research supp-ai`)**
   - Modul pendamping khusus interaksi suplemen–obat berbasis **SUPP.AI** (`https://supp.ai/api`, gratis tanpa key, lisensi CC BY-NC 4.0) dengan dukungan index SQLite lokal sekali pakai saat `SUPP_AI_DATA_DIR` diarahkan ke snapshot `20211020_01`.

## 2. Alur Eksekusi Pencarian
1. `load_env()` memuat `.env` dari CWD / `~/.config/sitaka-research/.env` / repo.
2. `search_all(query, tier_mode)` menjalankan Phase-1 secara paralel dan menyaring duplikat.
3. Jika `unpaywall` atau `opencitations` aktif, Phase-2A & 2B berjalan paralel memperkaya `pdf_url` & `citations`.
4. Hasil dikembalikan beserta ringkasan status tiap provider (`ok`, `skipped_missing_key`, `blocked`, `error`).
