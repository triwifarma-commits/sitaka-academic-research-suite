# Sitaka Academic Research Suite

> **25-Provider Academic Research Engine + Sitaka GSD Workflow Suite** — siap pakai untuk **Antigravity**, **Hermes**, **Claude Code**, **Codex**, dan **CLI Standalone**.

---

## Arsitektur

```mermaid
flowchart TD
    User["User / AI Agent (Antigravity, Hermes, Claude, Codex, CLI)"] --> Entry["SKILL.md / CLI (sitaka-research)"]
    Entry --> Wizard["4-Stage Setup Wizard & MCP Auto-Setup (setup_wizard.py)"]
    Wizard --> Env[".env (disinkronkan dari .env.example)"]
    Entry --> Router["Async Provider Router (25 Providers)"]
    Router --> T1["Tier 1: Free / Polite / Public Pool (18 Providers)"]
    Router --> T2["Tier 2: Free Key (3 Providers: CORE, SciX, Scopus Dev)"]
    Router --> T3["Tier 3: Freemium / Inst. Email / Paid-Only (4 Providers)"]
    Router --> Norm["Normalizer & DOI Deduplicator"]
    Norm --> Out["JSON / Terminal / Citation Matrix"]
    User --> GSD["Sitaka GSD Suite (27 Workflows, 12 Skills, 5 Agents)"]
```

Detail lengkap arsitektur ada di [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Prasyarat

- **Wajib:** **Python >= 3.10** (`python` / `py -3` di Windows, `python3` + `python3-venv` di Linux/macOS).
- **Direkomendasikan (untuk Global CLI & MCP):**
  - [`uv` / `uvx`](https://docs.astral.sh/uv/) — untuk registrasi global `sitaka-research` (`uv tool install --editable`) serta menjalankan `arxiv-mcp-server` (butuh Python 3.11+) dan `paper-search-mcp`.
  - `git` — diperlukan jika memasang `pubmed-mcp` (`aeghnnsw/pubmed-mcp`) di Stage 4 wizard.

---

## Instalasi Cepat (6-Step Installer + 4-Stage Wizard)

### Windows (PowerShell)
Jika PowerShell memblokir eksekusi skrip lokal, gunakan `-ExecutionPolicy Bypass`:
```powershell
git clone https://github.com/triwifarma-commits/sitaka-academic-research-suite.git
cd sitaka-academic-research-suite
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Flag opsional installer Windows:
- `-Dev` — instal dependensi development (`pytest`, `pytest-asyncio`)
- `-SkipWizard` — lewati wizard interaktif
- `-Platform <pilihan>` — mis. `-Platform 1,2`, `-Platform all`, atau `-Platform 7` (CLI standalone)
- `-Check` — cek prasyarat & jalankan `sitaka-research doctor` tanpa mengubah file

### Linux / macOS (Bash)
```bash
git clone https://github.com/triwifarma-commits/sitaka-academic-research-suite.git
cd sitaka-academic-research-suite
chmod +x install.sh && ./install.sh
```

Flag opsional installer Linux/macOS: `--dev`, `--skip-wizard`, `--platform <pilihan>`, `--check`.

### Apa yang dilakukan 6-Step Installer?
1. **Step 0 — Preflight Check:** Memverifikasi Python >= 3.10, `git`, dan `uv`/`uvx`.
2. **Step 1 — Virtualenv & Package:** Membuat `.venv` dan menjalankan `pip install -e .` (atau `.[dev]` bila `--dev`).
3. **Step 2 — Registrasi Global CLI:** Jika `uv` tersedia, menawarkan `uv tool install --editable` agar perintah `sitaka-research` bisa dipanggil dari direktori mana saja.
4. **Step 3 — Multi-Platform Skill Install (Idempoten):** Menyalin `SKILL.md`, `workflows/`, `skills/`, `agents/`, `mcp/`, dan `docs/` secara bersih (menghapus subdirektori lama sebelum salin ulang) ke **Antigravity**, **Hermes**, **Claude Code**, **Codex**, dan/atau **Shared Agents** (`~/.agents/skills/`).
5. **Step 4 — Sync `.env` & 4-Stage Setup Wizard:**
   - **Stage 1 (Shared Email):** Mengisi 1 email -> `OPENALEX_EMAIL`, `CROSSREF_EMAIL`, `UNPAYWALL_EMAIL`, dan `NCBI_EMAIL` (**18/25 provider langsung aktif**).
   - **Stage 2 (Mode Tier & Paket API Key + Live Ping 3-State):** Pilih paket `[1]` Gratis Tanpa Daftar (`SITAKA_TIER_MODE=free`, 18 provider), `[2]` +Free Key Pribadi (CORE, NASA ADS/SciX, Scopus Free Dev = 21), `[3]` +Freemium Key (SerpAPI, Springer Meta = 23), `[4]` +Email Institusi (IEEE Xplore, S2 Dedicated Key = 24), `[5]` +Berbayar Penuh (Web of Science Clarivate = 25), atau `[6]` Custom; ketik `'o'` buka browser; live ping 3-state (`VALID`/`INVALID`/`UNVERIFIED`).
   - **Stage 3 (API Cabang & Upgrade Opsional):** Konfigurasi `CROSSREF_MODE` (`auto`/`polite`/`plus`), `SEMANTIC_SCHOLAR_MODE` (`auto`/`public`/`key`), `CORE_API_ENDPOINT` (`works`/`outputs`), `NASA_ADS_BASE_URL` (`scixplorer`/`adsabs`), serta key upgrade opsional (`OPENALEX_API_KEY`, `NCBI_API_KEY`, `ZENODO_ACCESS_TOKEN`, `CROSSREF_PLUS_API_KEY`). Springer Nature tetap pada `meta` (Free Tier) karena `openaccess` butuh lisensi khusus.
   - **Stage 4 (MCP Auto-Setup):** Memasang/menggabungkan `pubmed-mcp`, `arxiv-mcp-server`, `paper-search-mcp`, dan `serpapi-mcp` ke Antigravity / Hermes / Claude Code / Codex secara aman dengan backup `*.bak.<timestamp>`.
6. **Step 5 — Auto-Doctor & Final Summary:** Menjalankan `sitaka-research doctor` dan mengingatkan restart agent bila MCP dipasang.

---

## Daftar 25 Provider Akademik

| # | Provider | Tier | Env Variable | Catatan & Link Daftar |
|---|---|---|---|---|
| 1 | **OpenAlex** | Free / Polite | `OPENALEX_EMAIL`, `OPENALEX_API_KEY` | Email gratis; key opsional 10x budget: https://openalex.org/settings/api-key |
| 2 | **Crossref** | Free / Polite | `CROSSREF_EMAIL`, `CROSSREF_MODE`, `CROSSREF_PLUS_API_KEY` | `auto`/`polite` (gratis) atau `plus` (berbayar): https://manage.crossref.org/keys |
| 3 | **arXiv** | Free | *(tidak perlu)* | Gratis langsung jalan |
| 4 | **Unpaywall** | Free (Phase-2 DOI Enricher) | `UNPAYWALL_EMAIL` | Memperkaya link PDF OA dari DOI hasil pencarian (tanpa `/v2/search`): https://unpaywall.org/products/api |
| 5 | **Europe PMC** | Free | *(tidak perlu)* | Gratis langsung jalan (timeout 30s; server EBI kadang lambat) |
| 6 | **DOAJ** | Free | *(tidak perlu)* | Gratis langsung jalan |
| 7 | **DBLP** | Free | *(tidak perlu)* | Bibliografi CS (endpoint publik kadang dibatasi anti-bot HTTP 202) |
| 8 | **OpenAIRE** | Free | *(tidak perlu)* | Gratis langsung jalan |
| 9 | **ERIC** | Free | *(tidak perlu)* | Gratis langsung jalan |
| 10 | **HAL Open Science** | Free | *(tidak perlu)* | Gratis langsung jalan |
| 11 | **Zenodo** | Free / Token | `ZENODO_ACCESS_TOKEN` *(opsional)* | Gratis 25/page; token opsional 100/page: https://zenodo.org/account/settings/applications/ |
| 12 | **bioRxiv / medRxiv** | Free | *(tidak perlu)* | Gratis langsung jalan (jendela 365 hari terakhir) |
| 13 | **PubMed / NCBI** | Free / Optional Key | `NCBI_EMAIL`, `NCBI_API_KEY` *(opsional)* | Gratis 3 req/s tanpa key; key gratis naik ke 10 req/s: https://account.ncbi.nlm.nih.gov/settings/ (klik email/username → *Account Settings* → *API Key Management*; 1 key aktif/akun) |
| 14 | **Semantic Scholar** | Free Pool / Inst. Key | `SEMANTIC_SCHOLAR_API_KEY`, `SEMANTIC_SCHOLAR_MODE` | `auto`/`public` gratis; key dedicated **wajib email institusi**: https://www.semanticscholar.org/product/api |
| 15 | **CORE** | Freemium Key | `CORE_API_KEY`, `CORE_API_ENDPOINT` | Free key 1.000/hari + full-text & tier berbayar (`works`/`outputs`): https://core.ac.uk/services/api |
| 16 | **NASA ADS / SciX** | Free Personal Key | `NASA_ADS_API_KEY`, `NASA_ADS_BASE_URL` | 5.000 req/hari gratis via SciX: https://scixplorer.org/scixhelp/api-scix/ |
| 17 | **Scopus (Elsevier)** | Free Dev Key / Freemium | `SCOPUS_API_KEY` | Free dev key (`STANDARD`); abstract lengkap butuh lisensi institusi: https://dev.elsevier.com/ |
| 18 | **Springer Nature** | Freemium Key | `SPRINGER_API_KEY`, `SPRINGER_API_MODE` | Free Tier hanya `meta` (`openaccess` butuh lisensi khusus): https://dev.springernature.com/ |
| 19 | **IEEE Xplore** | Inst. Email Key | `IEEE_API_KEY` | **Wajib email institusi/perusahaan**; full-text berbayar: https://developer.ieee.org/ |
| 20 | **Google Scholar (SerpAPI)** | Freemium Key | `SERPAPI_API_KEY` | Free 100/bln & paket berbayar (+MCP): https://serpapi.com/ |
| 21 | **Web of Science (Clarivate)** | Paid Only | `WOS_API_KEY`, `WOS_DATABASE_ID` | **Wajib lisensi berbayar Clarivate** (+InCites companion docs): https://developer.clarivate.com/apis/wos |
| 22 | **DataCite** | Free | *(tidak perlu)* | Open DOI registry (dataset, preprint, software, artikel) |
| 23 | **PLOS** | Free | *(tidak perlu)* | Open-access peer-reviewed science & medicine journals |
| 24 | **PubMed Central (PMC OA)** | Free | `NCBI_API_KEY` *(opsional)* | Free OA full-text archive via NCBI PMC (3 req/s gratis; key 10 req/s) |
| 25 | **OpenCitations** | Free (Phase-2 Citation Enricher) | *(tidak perlu)* | Memperkaya jumlah sitasi dari DOI hasil pencarian (`index/v2`) |

Panduan lengkap cara mendapatkan tiap API Key ada di [docs/API_KEYS_GUIDE.md](docs/API_KEYS_GUIDE.md), dan panduan MCP ada di [mcp/README.md](mcp/README.md).

---

## Penggunaan CLI

```bash
# Cek status .env, cabang API, tool MCP (uv/uvx/git), & provider yang butuh key
sitaka-research doctor

# Lihat tabel 25 provider beserta status aktifnya
sitaka-research list-providers

# Jalankan 4-Stage Setup Wizard kapan saja (tambah --reconfigure untuk ganti key lama)
sitaka-research setup
sitaka-research setup --reconfigure
sitaka-research setup --check

# Pencarian lintas semua provider aktif (atau paksa mode gratis saja via --tier free)
sitaka-research search "retrieval augmented generation" --limit 5
sitaka-research search "retrieval augmented generation" --tier free --limit 5

# Pencarian JSON pada provider tertentu
sitaka-research search "climate adaptation" --providers openalex crossref arxiv --json

# Modul biomedis SUPP.AI (live API gratis tanpa key, atau offline via SUPP_AI_DATA_DIR)
sitaka-research supp-ai "ginkgo" --limit 10
sitaka-research supp-ai "ginkgo" --with "warfarin" --json
```

---

## Troubleshooting

- **PowerShell menolak menjalankan `install.ps1`:** Jalankan dengan `powershell -ExecutionPolicy Bypass -File .\install.ps1`.
- **Windows menemukan stub Microsoft Store Python:** Install Python 3.10+ resmi dari https://www.python.org/downloads/ (centang *Add Python to PATH*), atau pastikan `py -3` tersedia. Installer otomatis fallback ke `py -3` bila `python` mengarah ke stub kosong.
- **Perintah `sitaka-research` tidak dikenali di terminal baru:** Pastikan registrasi global via `uv tool install --editable .` sudah dijalankan (dan `%USERPROFILE%\.local\bin` atau `~/.local/bin` ada di `PATH`), atau panggil langsung `.venv\Scripts\sitaka-research.exe` (Windows) / `.venv/bin/sitaka-research` (Linux/macOS).
- **MCP server belum muncul di AI Agent:** Restart penuh AI Agent / IDE Anda setelah Stage 4 selesai. Untuk `arxiv-mcp-server`, pastikan Python 3.11+ tersedia untuk `uvx`.

---

## Uninstall

1. Hapus folder skill pada platform yang dipasang (mis. `~/.gemini/config/skills/sitaka-academic-research-suite`, `~/.hermes/skills/sitaka-academic-research-suite`, `~/.claude/skills/sitaka-academic-research-suite`, `~/.codex/skills/sitaka-academic-research-suite`, `~/.agents/skills/sitaka-academic-research-suite`).
2. Jika didaftarkan secara global via `uv`, jalankan: `uv tool uninstall sitaka-academic-research-suite`.
3. Jika memasang `pubmed-mcp` / folder arXiv via wizard, hapus `~/.sitaka/` serta entri terkait di `mcp_config.json` (backup lama tersedia di `*.bak.<timestamp>`).
4. Hapus direktori repositori lokal `sitaka-academic-research-suite/`.

---

## Struktur Repositori

```text
sitaka-academic-research-suite/
├── SKILL.md                  # Master manifest untuk AI Agent
├── README.md                 # Dokumentasi utama
├── .env.example              # Template API Key, opsi cabang 25 provider, & SUPP_AI_DATA_DIR
├── install.ps1               # 6-step installer Windows (UTF-8 BOM)
├── install.sh                # 6-step installer Linux/macOS
├── pyproject.toml            # Packaging Python (zero pydantic / Rust build)
├── src/sitaka_research/      # Engine 25 provider + modul SUPP.AI + CLI
│   ├── config.py
│   ├── models.py
│   ├── supp_ai.py
│   ├── cli.py
│   └── providers/
│       ├── base.py
│       ├── free_providers.py
│       ├── keyed_providers.py
│       └── registry.py
├── scripts/
│   └── setup_wizard.py       # 4-stage setup wizard + MCP auto-setup
├── mcp/                      # Template MCP terverifikasi & README
├── workflows/                # 27 GSD workflows Sitaka
├── skills/                   # 12 GSD skills Sitaka
├── agents/                   # 5 GSD agents Sitaka
├── docs/
│   ├── ARCHITECTURE.md
│   ├── API_KEYS_GUIDE.md
│   └── providers/
└── tests/                    # Unit tests (pytest)
```

## Lisensi
MIT License — lihat [LICENSE](LICENSE).
