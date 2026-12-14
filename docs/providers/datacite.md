# DataCite — Official API Reference

- **API Overview & Docs:** https://support.datacite.org/docs/api
- **REST API Guide:** https://support.datacite.org/docs/rest-api
- **Pagination & Rate Limits:** https://support.datacite.org/docs/pagination | https://support.datacite.org/docs/rate-limit
- **Source Code Repo (`lupo`):** https://github.com/datacite/lupo.git
- **Public Search Endpoint (Used by Sitaka):**
  `GET https://api.datacite.org/dois?query=...&page[size]=...`

## Authentication & Rate Limits
- **No Login / No API Key Required** for searching and reading public DOI metadata (DataCite Fabrica login is only for members/repositories minting or updating DOIs).
- **Official Rate Limits per 5 minutes (per IP):**
  - **Unidentified (Anonymous):** **500 requests / 5 minutes**.
  - **Identified (Polite Pool):** **1,000 requests / 5 minutes** when an email address is included in the `User-Agent` header or `mailto=` parameter. Sitaka automatically includes an email in `User-Agent` whenever `CROSSREF_EMAIL`, `UNPAYWALL_EMAIL`, or `NCBI_EMAIL` is set in `.env` (no extra variable required).
  - **Authenticated (Fabrica Members):** **3,000 requests / 5 minutes**.

## Sitaka Parameters & Behavior
- `page[size]` is automatically clamped to `1`–`1000` (official DataCite range `0–1000`, API default `25`) with `timeout=30.0s` and lightweight `HTTP 429` retry (max `1x`).
- JSON:API response parsing (`data[].attributes`):
  - `title`: prefers the primary title without `titleType` from `titles[]`.
  - `abstract`: prefers `descriptionType="Abstract"` from `descriptions[]` and strips HTML tags via `_clean_html()`.
  - `venue`: prefers `container.title` (for articles/proceedings) with fallback to `publisher`.
  - `pdf_url`: extracts the first `.pdf` link from `contentUrl[]`.
  - `open_access`: inspects `rightsList[]` (`closedAccess`/`embargoedAccess` → `False`; otherwise `True`, or `True` if `pdf_url` is present).

## MCP Server Status
- No official DataCite organization MCP server exists (`mcp_template=""`).
- External community options are available on GitHub (`cyanheads/datacite-mcp-server` and `theluckystrike/datacite-research-datasets-doi-mcp`).
