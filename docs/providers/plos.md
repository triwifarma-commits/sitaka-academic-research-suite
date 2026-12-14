# PLOS (Public Library of Science) — Official API Reference

- **API Portal & Docs:** https://api.plos.org/
- **Solr FAQ & Rate Limits:** https://api.plos.org/solr/faq/
- **Solr Search Fields:** https://api.plos.org/solr/search-fields/
- **Search Endpoint (Used by Sitaka):**
  `GET https://api.plos.org/search?q=...&fq=doc_type:full&rows=...&wt=json&fl=id,title_display,author_display,publication_date,journal,abstract`

## Authentication & Rate Limits
- **100% Free Without Login / Without API Key.**
- **Official Rate Limits (PLOS Solr FAQ):**
  - Maximum **7,200 requests / day**, **300 requests / hour**, and **10 requests / minute**.
  - Maximum **100 rows per request** (Sitaka automatically clamps `rows` to `1`–`100`).

## Sitaka Behavior & Parsing
- Sends `fq=doc_type:full` so search results return full articles only (excluding Solr section/figure sub-documents).
- Lightweight `HTTP 429`/`503` retry (max `1x`).
- Cleans `title_display` and `abstract` via `_clean_html()`.
- For PLOS DOIs (`10.1371/...`), automatically builds:
  - `url`: `https://journals.plos.org/plosone/article?id=<doi>`
  - `pdf_url`: `https://journals.plos.org/plosone/article/file?id=<doi>&type=printable`

## MCP Server Status
- No official PLOS MCP server exists (`mcp_template=""`).
- Third-party community options are available on GitHub (`pipeworx-io/mcp-plos`).
