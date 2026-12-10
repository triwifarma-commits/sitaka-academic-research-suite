# OpenAlex — Official API Reference

- **Base URL:** `https://api.openalex.org`
- **Auth / Free API Key:** https://help.openalex.org/api/authentication/
- **Quickstart:** https://help.openalex.org/quickstart/
- **Endpoints Index:** https://help.openalex.org/api/endpoints/
- **LLM Quick Reference:** https://help.openalex.org/api/llm-quick-reference/
- **OpenAPI Spec:** https://help.openalex.org/openapi.json
- **License:** CC0 (free to store, display, and redistribute commercially)

## Authentication & Budget
- Gratis tanpa API Key untuk mulai mencoba.
- **Free API Key** menaikkan budget harian **10×** (daftar di https://help.openalex.org/api/authentication/).
- Kirim API Key melalui query parameter `api_key=YOUR_KEY`.
- Env variables di Sitaka: `OPENALEX_API_KEY` (disarankan) dan `OPENALEX_EMAIL` (opsional/polite).

## Example Request
```bash
curl "https://api.openalex.org/works?filter=publication_year:2024,is_oa:true&per_page=10&api_key=YOUR_KEY"
```

## Key Notes
- Default corpus: 300M+ curated works (`corpus=all` menambah ~60% expansion/datasets).
- Gunakan `per_page` (default 25, max 100) untuk pagination.
- Filter berdasarkan ID (OpenAlex ID, DOI, ORCID, ROR, ISSN), bukan nama string.
- Semua field teks eksternal (title, abstract, affiliation) tidak disanitasi oleh OpenAlex — escape output jika ditampilkan di HTML/web.
