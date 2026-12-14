# Google Scholar (SerpAPI) — Official API Reference

- **Register / Free Tier Key (250 searches/month):** https://serpapi.com/ (pricing: https://serpapi.com/pricing)
- **Google Scholar API Docs:** https://serpapi.com/google-scholar-api
- **Google Scholar Organic Results:** https://serpapi.com/google-scholar-organic-results
- **Google Scholar Cite API (BibTeX/APA/MLA):** https://serpapi.com/google-scholar-cite-api
- **Reference Scraper Repo:** https://github.com/serpapi/google-scholar-scraper.git
- **MCP Template in Sitaka:** `mcp/serpapi-mcp.json` (official SerpAPI Remote Streamable HTTP)

## Authentication, Quota & Sitaka Behavior
- Required query parameter: `api_key=<SERPAPI_API_KEY>` (`SERPAPI_API_KEY` in `.env`).
- Sitaka endpoint: `GET https://serpapi.com/search.json?engine=google_scholar&q=...&num=...&api_key=<SERPAPI_API_KEY>`
- **Official Free Plan Quota:** **250 searches/month** (**250 req/hr** rate limit). Failed/error requests and identical cached hits (1-hour cache window) **do not** count against your monthly quota.
- `num` is automatically clamped by Sitaka to `1`–`20` (official Google Scholar API range; API default `10`).
- Lightweight `HTTP 429` retry up to `1x` (respecting `Retry-After` capped at `3.0s`).
- Result parsing:
  - `pdf_url` & `open_access`: extracted from `organic_results[].resources[]` with format `PDF` (or `.pdf` links).
  - `year`: extracted from `publication_info.summary` (4-digit year regex `19xx`/`20xx`).
  - `citations`: reads `inline_links.cited_by.total` via `_safe_count`.
- **Google Scholar Cite API (`engine=google_scholar_cite`):** Not called automatically during search because each call consumes 1 search credit; invoke manually/selectively or via `serpapi-mcp`.
