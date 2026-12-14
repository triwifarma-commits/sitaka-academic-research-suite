# Unpaywall — Official API Reference

- **Base URL:** `https://api.unpaywall.org/v2`
- **API Docs:** https://unpaywall.org/products/api
- **Data Format Schema:** https://unpaywall.org/data-format
- **Auth:** Requires `?email=YOUR_EMAIL` (`UNPAYWALL_EMAIL`, free without account signup or API key).
- **Rate Limit:** Up to **100,000 calls/day** (for local bulk access, *Database Snapshots* / *Data Feeds* are available).

## Endpoints & Current Policy
- `GET /v2/:doi?email=YOUR_EMAIL`: Returns Open Access status (`is_oa`), `best_oa_location`, `oa_locations` list, and bibliographic metadata (`title`, `z_authors`, `year`, `journal_name`).
- `GET /v2/search?query=...`: **Retired since September 18, 2026 (`410 Gone`)**. Full-text keyword search is directed to **OpenAlex** (`https://api.openalex.org/works?search=...`).

## Sitaka Behavior
- **Phase-2 DOI → PDF Enricher:** Automatically enriches `pdf_url` and `open_access` on Phase-1 search results that have a DOI (`best_oa_location.url_for_pdf` with fallback to `oa_locations`).
- **Direct DOI Lookup:** Invoking `--providers unpaywall` directly with a DOI query (e.g., `10.1038/nature12373` or `https://doi.org/...`) resolves `GET /v2/<doi>` and returns a complete `PaperRecord`. Plain keyword queries return `[]` without calling `/v2/search`.
- **Engine & MCP:** Uses native `httpx.AsyncClient` (avoids the unmaintained PyPI `unpywall` package, which depends on sync `pandas`/`requests` and calls the retired `/v2/search` endpoint). For MCP access, use the official `mcp/openalex-mcp.json` (OpenAlex embeds Unpaywall's `open_access` and `best_oa_location` data), or external community server `unpaywall-mcp-server`.
