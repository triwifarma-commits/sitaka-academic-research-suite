# CORE API v3 — Official Reference

- **Official API v3 Docs:** https://api.core.ac.uk/docs/v3
- **Register Free API Key (Opsional):** https://core.ac.uk/services/api
- **Search Works Endpoint:** `GET https://api.core.ac.uk/v3/search/works`
- **Search Outputs Endpoint:** `GET https://api.core.ac.uk/v3/search/outputs/`

## Authentication & Rate Limits
- **Tanpa API Key (Gratis, langsung jalan):**
  - Tidak perlu registrasi atau header `Authorization`.
  - Limit: **100 tokens/hari, maksimal 10 request/menit** (*catatan: full-text tidak tersedia tanpa key*).
- **Dengan Free API Key (`CORE_API_KEY`, Opsional):**
  - Header `Authorization: Bearer <CORE_API_KEY>` (atau query param `api_key=<CORE_API_KEY>`).
  - **Personal user:** 1,000 tokens/hari (25/menit) + akses full-text.
  - **Academic user:** 5,000 tokens/hari (10/menit) + akses full-text.
- Cek sisa kuota di header respons: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Retry-After`.

## Query & Key Fields
- Mendukung query field lookup, mis. `q=title:"sustainable development goals"` atau `q=yearPublished:2024`.
- Endpoint cabang di Sitaka (`CORE_API_ENDPOINT`): `works` (terdeduplikasi, default) atau `outputs` (mentah per repositori).
- Field utama: `title`, `authors`, `yearPublished`, `doi`, `abstract`, `downloadUrl`, `sourceFulltextUrls`, `publisher`, `references`, `sdg`, `subjects`.
