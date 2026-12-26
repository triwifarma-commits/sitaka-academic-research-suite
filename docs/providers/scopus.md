# Scopus / Elsevier — Official API Reference

- **Developer Portal & Create API Key:** https://dev.elsevier.com/ (click *My API Key* → *Create API Key*)
- **API Docs Overview:** https://dev.elsevier.com/api_docs.html
- **Authentication API (WADL):** https://dev.elsevier.com/documentation/AuthenticationAPI.wadl
- **ScienceDirect Search API (WADL):** https://dev.elsevier.com/documentation/ScienceDirectSearchAPI.wadl
- **Article Retrieval API (WADL):** https://dev.elsevier.com/documentation/ArticleRetrievalAPI.wadl
- **Article Metadata API (WADL):** https://dev.elsevier.com/documentation/ArticleMetadataAPI.wadl

## Authentication & Rate Limits
- Required headers: `X-ELS-APIKey: <SCOPUS_API_KEY>` and `Accept: application/json`
- Env variables in Sitaka:
  - `SCOPUS_API_KEY` — required (Free Developer Key).
  - `SCOPUS_INSTTOKEN` *(optional)* — when set, Sitaka sends `X-ELS-Insttoken` and `view=COMPLETE` (for `dc:description` abstracts and full author lists under an institutional license).
- Search endpoint in Sitaka: `GET https://api.elsevier.com/content/search/scopus`
- **Free Dev Key (`STANDARD`) Quota & Limits:**
  - **20,000 requests / 7 days** (`X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`), max **9 req/s** throttle.
  - Maximum `count=25` per request on the Free Dev Key service level (`count=200` returns `400 INVALID_INPUT`); Sitaka automatically clamps `count` to `1`–`25`.
  - `view=COMPLETE` without an institutional IP / `X-ELS-Insttoken` returns `401 AUTHORIZATION_ERROR`.

## Journal Metrics (`journal_rank_lookup`)
- Endpoint: `GET https://api.elsevier.com/content/serial/title/issn/{issn}` (or `?title=`) with `view=CITESCORE`, which works with the Free Dev Key. `view=ENHANCED` returned `401` with that key.
- Returns SJR, SNIP, CiteScore, and CiteScore percentiles per subject. It has no SJR quartile, so Sitaka derives quartiles from the percentiles and labels them as CiteScore quartiles.
- Results are cached per ISSN or exact title for 30 days (7 days when not found) in `~/.cache/sitaka-research/` (set `SITAKA_JOURNAL_RANK_CACHE=0` to bypass).
- Responses can echo the API key inside `link` URLs. Never log or share a raw response.

## Query Behavior, Parsing & MCP
- Plain queries are automatically wrapped in `TITLE-ABS-KEY(...)`, while queries already using Scopus operators (such as `TITLE(...)`, `DOI(...)`, `AUTH(...)`) are forwarded verbatim.
- `open_access` is read from `openaccessFlag` / `openaccess`, and `url` prioritizes the Scopus web link (`link[@ref='scopus']`) with fallback to DOI / `prism:url`.
- **MCP:** No official Elsevier MCP server exists. External community options are available on PyPI (`uvx scopus-mcp-server` from `qwe4559999/scopus-mcp`, or `oliviercaron/scopus-mcp-extended`).
