# MCP Server Templates — Sitaka Academic Research Suite

Folder ini berisi template konfigurasi MCP server terverifikasi untuk **Antigravity**, **Hermes**, **Claude Code**, dan **Codex**.

| File | MCP Server | Transport / Instalasi | Cakupan Provider | Env Variable | Prasyarat |
|---|---|---|---|---|---|
| `pubmed-mcp.json` | `aeghnnsw/pubmed-mcp` | Local stdio via venv (`~/.sitaka/mcp-servers/pubmed-mcp`, pin `mcp<2`) | PubMed / NCBI | `NCBI_EMAIL`, `NCBI_API_KEY` *(opsional, 10 req/s; gratis 3 req/s tanpa key)* | `git`, Python 3.10+ |
| `arxiv-mcp.json` | `arxiv-mcp-server` | `uvx` stdio (`--storage-path` absolut) | arXiv (cari + baca PDF) | *(gratis, tanpa key)* | `uv`/`uvx`, **Python 3.11+** |
| `paper-search-mcp.json` | `paper-search-mcp` | `uvx --with "mcp<2"` stdio | arXiv, PubMed, bioRxiv, medRxiv, Semantic Scholar, Crossref, CORE, IEEE | `SEMANTIC_SCHOLAR_API_KEY`, `CORE_API_KEY`, `IEEE_API_KEY` *(opsional)* | `uv`/`uvx` |
| `serpapi-mcp.json` | `serpapi-mcp` | Remote Streamable HTTP (resmi SerpAPI) | Google Scholar via SerpAPI | `SERPAPI_API_KEY` | Akun SerpAPI |

## Catatan Penting Konfigurasi

1. **Setup Otomatis (Disarankan):** Jalankan `sitaka-research setup` (atau `python scripts/setup_wizard.py`) dan pilih **Stage 4 (MCP Auto-Setup)**. Wizard akan:
   - Meng-clone `https://github.com/aeghnnsw/pubmed-mcp.git` ke `~/.sitaka/mcp-servers/pubmed-mcp` dalam venv terisolasi.
   - Membuat folder penyimpanan absolut untuk `arxiv-mcp-server` (`~/.sitaka/arxiv_papers`).
   - Memakai native CLI (`hermes mcp add`, `claude mcp add -s user`, `codex mcp add`) bila tersedia, atau melakukan *atomic merge* dengan backup `*.bak.<timestamp>` untuk Antigravity (`~/.gemini/config/mcp_config.json`) / `~/.claude.json`.
2. **`serpapi-mcp` Remote Streamable HTTP:**
   - **Antigravity:** memakai URL path-based: `https://mcp.serpapi.com/${SERPAPI_API_KEY}/mcp` (`serverUrl`).
   - **Hermes / Claude Code / Codex:** memakai endpoint `https://mcp.serpapi.com/mcp` dengan header `Authorization: Bearer ${SERPAPI_API_KEY}`.
3. **`paper-search-mcp`:** Tidak memakai `CROSSREF_MAILTO` — gunakan `SEMANTIC_SCHOLAR_API_KEY`, `CORE_API_KEY`, dan `IEEE_API_KEY` sesuai kebutuhan.
4. **Restart Agent:** Setelah menambahkan atau mengubah server MCP, restart agent/IDE Anda agar daftar tool MCP termuat ulang.
