# CORE API v3 — Official Reference

- **Official API v3 Docs:** https://api.core.ac.uk/docs/v3
- **Register Free API Key:** https://core.ac.uk/services/api
- **Search Works Endpoint:** `GET https://api.core.ac.uk/v3/search/works/` *(trailing `/` required to avoid `301`)*
- **Search Outputs Endpoint:** `GET https://api.core.ac.uk/v3/search/outputs/`
- **MCP Integration:** Included in `mcp/paper-search-mcp.json` (forwards `CORE_API_KEY`).

## Authentication & Rate Limits
- **Without API Key (Unauthenticated):** 100 tokens/day, max **10 req/min** (*no full-text access* — shared quota hits `HTTP 429` quickly, so Sitaka classifies it as `tier="free_key"` / `freemium_key`).
- **With Free Personal Key (`CORE_API_KEY`):**
  - Header `Authorization: Bearer <CORE_API_KEY>` (or query param `api_key=<CORE_API_KEY>`).
  - **Personal user:** 1,000 tokens/day, max **25 req/min** + full-text access.
  - **Academic user (non-supporting):** 5,000 tokens/day, max 10 req/min.
  - **Supporting/Sustaining institution & VIP:** higher / custom quotas.
- Monitor remaining quota via response headers `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Retry-After`.

## Queries, Fields & PDF Policy
- Supports `AND`, `+`, `OR`, `(...)`, range filters (`yearPublished>=2020`), and `_exists_:fullText` (max `limit=100`).
- `CORE_API_ENDPOINT` branches in Sitaka: `works` (deduplicated + `citationCount`, default) or `outputs` (raw per-repository records).
- `COREProvider` prioritizes `display`/`reader` links for `url`, `downloadUrl`/`links[download]`/`sourceFulltextUrls` for `pdf_url`, and `journals[0].title` with fallback to `publisher` for `venue`.
- **PDF Download Policy:** Use `downloadUrl` or the official `GET /v3/outputs/{id}/download` endpoint; systematic direct harvesting outside the API (`fileserver-az.core.ac.uk`) is prohibited.
