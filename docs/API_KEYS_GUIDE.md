# Panduan Akses & API Key (25 Provider — Klasifikasi Nyata)

Jalankan `sitaka-research setup` (atau `python scripts/setup_wizard.py`) untuk panduan interaktif 4-Stage beserta live-check otomatis. Gunakan `--reconfigure` untuk mengganti key yang sudah ada, atau `--check` untuk melihat status 25 provider.

---

## 1. Benar-Benar Gratis Tanpa API Key (18 Provider)
Dua belas provider jalan tanpa syarat apa pun: **arXiv, DOAJ, OpenAIRE, ERIC, HAL Open Science, bioRxiv/medRxiv, DataCite, PLOS, PubMed Central (PMC OA), OpenCitations (Phase-2 Citation Enricher), Europe PMC** *(server EBI kadang lambat)*, dan **DBLP** *(saat ini sering terkena anti-bot HTML 202)*.
Enam provider lagi gratis cukup mengisi **1 shared email** di Stage 1 wizard (atau *public pool*):
- **OpenAlex (`OPENALEX_EMAIL` / opsional `OPENALEX_API_KEY`)**: Gratis tanpa key; email masuk *polite pool*; key gratis menaikkan budget **10×** di https://openalex.org/settings/api-key.
- **Crossref (`CROSSREF_EMAIL` / `CROSSREF_MODE` / opsional berbayar `CROSSREF_PLUS_API_KEY`)**: Gratis *Polite Pool* (`polite`/`auto`); *Metadata Plus* adalah tier berbayar di https://manage.crossref.org/keys.
- **Unpaywall (`UNPAYWALL_EMAIL`)**: Wajib email gratis (tanpa daftar). Berjalan sebagai **Phase-2 DOI → PDF Enricher** (`/v2/<doi>` karena `/v2/search` sudah `410 Gone`).
- **Zenodo (`ZENODO_ACCESS_TOKEN` opsional)**: Gratis 25/page; token gratis menaikkan ke 100/page di https://zenodo.org/account/settings/applications/tokens/new/.
- **PubMed / NCBI & PMC (`NCBI_EMAIL` / opsional `NCBI_API_KEY`)**: Gratis **3 req/s** tanpa key; key gratis menaikkan ke **10 req/s** di https://account.ncbi.nlm.nih.gov/settings/.
- **Semantic Scholar (`SEMANTIC_SCHOLAR_MODE=auto|public`)**: Bisa dipakai gratis via *public shared pool* (limit ketat / rawan `429`), sementara pengajuan key dedicated mewajibkan **email institusi**.

---

## 2. Gratis Pakai API Key (Email Pribadi Bisa)
1. **CORE (`CORE_API_KEY` + `CORE_API_ENDPOINT`)**: Ada akses gratis terbatas, **free personal key** di https://core.ac.uk/services/api (**1.000/hari + full-text**), dan tier berbayar institusi/VIP. Cabang: `works` (default) / `outputs`.
2. **NASA ADS / SciX (`NASA_ADS_API_KEY`)**: Daftar gratis di https://scixplorer.org/scixhelp/api-scix/ (kuota **5.000 req/hari** via `api.scixplorer.org`; jangan tertukar dengan `api.nasa.gov`).
3. **Scopus / Elsevier (`SCOPUS_API_KEY`)**: **Free Developer Key** di https://dev.elsevier.com/ memberi akses pencarian metadata `STANDARD`; abstract lengkap & full-text ScienceDirect butuh langganan/IP institusi atau `X-ELS-Insttoken`.

---

## 3. Freemium (Ada Model Gratis Terbatas & Tier Berbayar)
1. **Google Scholar via SerpAPI (`SERPAPI_API_KEY`)**: Tier gratis **100 pencarian/bulan** di https://serpapi.com/; paket berbayar di atas kuota.
2. **Springer Nature (`SPRINGER_API_KEY`)**: **Free Tier** di https://dev.springernature.com/ hanya membuka **Metadata API v2 (`meta`)**. Endpoint **`openaccess`**, **TDM**, dan **Pharma** membutuhkan lisensi/entitlement khusus — tidak terbuka pada Free Meta key biasa.

---

## 4. Key Wajib / Prioritas Email Institusi atau Organisasi
1. **IEEE Xplore (`IEEE_API_KEY`)**: Daftar di https://developer.ieee.org/ dengan **email institusi/kampus/perusahaan** (*Chargeable Full-Text* terpisah).
2. **Semantic Scholar Dedicated Key (`SEMANTIC_SCHOLAR_API_KEY`)**: Pengajuan key via formulir di https://www.semanticscholar.org/product/api#api-key memberikan rate limit awal **1 RPS** terdedikasi (`x-api-key`) dan memprioritaskan institusi akademik/riset, nirlaba, atau pemerintah (bila tidak punya key, tetap pakai `SEMANTIC_SCHOLAR_MODE=public` pada shared pool `1000 req/s` global).

---

## 5. Memang Berbayar / Lisensi Khusus Saja
- **Web of Science (`WOS_API_KEY`) & InCites (`Clarivate`):** Wajib kontrak/lisensi berbayar di https://developer.clarivate.com/apis/wos (`docs/providers/wos.md`).
- **Cabang Berbayar Lainnya:** `Crossref Metadata Plus`, `Springer OpenAccess / TDM / Pharma`, `IEEE Chargeable Full-Text`, `Scopus Complete / ScienceDirect Full-Text`, `SerpAPI Paid`.

---

## 6. Modul Biomedis & Integrasi MCP Server
- **SUPP.AI (`sitaka-research supp-ai`):** Gratis tanpa key lewat `https://supp.ai/api` (lisensi CC BY-NC 4.0), atau isi `SUPP_AI_DATA_DIR` di `.env` jika memakai snapshot dataset lokal (`20211020_01`).
- **MCP Server:** Template siap pakai tersedia di `mcp/`: `pubmed-mcp.json` (`aeghnnsw/pubmed-mcp`), `arxiv-mcp.json` (`arxiv-mcp-server`), `paper-search-mcp.json` (`paper-search-mcp`), dan `serpapi-mcp.json` (`serpapi-mcp` Remote HTTP). Lihat `mcp/README.md`.
