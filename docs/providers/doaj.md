# DOAJ (Directory of Open Access Journals) — Official API Reference

- **Base URL:** `https://doaj.org/api/` (Article Search: `https://doaj.org/api/search/articles/{search_query}`)
- **API v4 Docs:** https://doaj.org/api/v4/docs
- **Metadata FAQ:** https://doaj.org/docs/faq/
- **OAI-PMH Service:** https://doaj.org/docs/oai-pmh/
- **Public Data Dump:** https://doaj.org/docs/public-data-dump/
- **Journal CSV (updated every 60 minutes):** https://doaj.org/csv
- **License:** CC0 1.0 Universal (article/journal metadata may be freely downloaded and reused)

## Setup & Usage (Public vs. Publisher)
- **Public Search & Read (Researchers / AI Agents):** **100% free without an API key, account, or email.** Public endpoints:
  - `GET /api/search/articles/{search_query}` (used by `DOAJProvider` in Sitaka)
  - `GET /api/search/journals/{search_query}`
  - `GET /api/articles/{article_id}` & `GET /api/journals/{journal_id}`
- **Publisher API Key (`DOAJ_API_KEY`, optional):** Only for registered publishers (`doaj.org/account/login` -> *My Account* -> *Settings*) to upload/CRUD article metadata and applications (`POST/PUT/DELETE /api/articles`, `/api/applications`, `/api/bulk/...`). **Not required** for literature search.
- **Rate Limit:** **2 requests/second** (bursts up to 5 requests queued by the server).

## Query Syntax & Technical Notes
- **Short Fields (Articles):** `title:`, `doi:`, `issn:`, `publisher:`, `abstract:`.
- **Elasticsearch Dot Notation:** e.g., `bibjson.journal.title.exact:"Journal of Science"`.
- **Sorting:** `sort=field:asc|desc` parameter (e.g., `sort=bibjson.title:desc`).
- **Disabled Features:** wildcards (`*`), regex (`/regex/`), fuzzy (`~`), and proximity search are not permitted on DOAJ API queries.
- **v4.0.1 Normalization:** `bibjson.identifier[].type` is normalized to lowercase (`doi`, `pissn`, `eissn`); `DOAJProvider` reads `doi` case-insensitively and extracts `pdf_url` when `bibjson.link` has `PDF` content type or `.pdf` extension.
- **MCP:** No official DOAJ MCP server exists. External community options exist (`doaj-open-access-journals-mcp` Remote HTTP or `@pipeworx/mcp-doaj` npm).
