# Springer Nature — Official API Reference

- **Developer Portal & Free Basic Plan Signup:** https://dev.springernature.com/
- **Introduction & Docs:** https://dev.springernature.com/docs/introduction/
- **Metadata API v2 (`SPRINGER_API_MODE=meta`, default):** https://dev.springernature.com/products/meta-data/
  - Endpoint: `GET https://api.springernature.com/meta/v2/json?q=...&p=10&api_key=<SPRINGER_API_KEY>`
  - Coverage: bibliographic metadata & abstracts for millions of journal articles, books, book chapters, and protocols.
  - Plans: **Basic Plan (Free)** — **500 hits/day**, **100 hits/min**, 1 API key per account; **Premium Plan** (10,000 hits/day, 300 hits/min, multiple keys, advanced filters).
- **Open Access API (`SPRINGER_API_MODE=openaccess`):** https://dev.springernature.com/products/open-access/
  - Metadata JSON Endpoint: `GET https://api.springernature.com/openaccess/json?q=...&p=10&api_key=<SPRINGER_API_KEY>`
  - Full-Text JATS XML Endpoint: `GET https://api.springernature.com/openaccess/jats?q=...&p=10&api_key=<SPRINGER_API_KEY>`
  - Official Plans: **Basic Plan (Free)** — **500 hits/day**, **100 hits/min**, 1 API key per account; **Premium Plan** (10,000 hits/day, 300 hits/min).
  - *Key note:* Ensure your key/account on the portal has the Open Access API entitlement enabled if using `openaccess` mode (`HTTP 403` indicates the key lacks entitlement for that endpoint/content).
- **Other Specialized / Beta / Licensed Products (outside Sitaka's standard search endpoints):**
  - **LifeScience Meta API (BETA):** https://dev.springernature.com/products/lifescience-meta-api/ (90,000+ curated protocols; Free: 50 hits/day, 10 results/hit; Premium: 250 hits/day, 20 results/hit).
  - **Full Text API (TDM):** https://dev.springernature.com/products/tdm/ (subscription/enterprise & pay-as-you-go XML/HTML/text full-text access).
  - **Pharma API Bundle / AdisInsight APIs:** https://dev.springernature.com/products/pharma-api-bundle/ (Drugs, Trials, Timelines, Safety APIs — commercial license).

## Authentication, Parameters & Sitaka Behavior
- Authenticated via query parameter: `api_key=<SPRINGER_API_KEY>`.
- Env variables in Sitaka:
  - `SPRINGER_API_KEY` — required for `springer_nature`.
  - `SPRINGER_API_MODE` — `meta` (default) or `openaccess` (any other value safely falls back to `meta`).
- `p` (page size) is automatically clamped by Sitaka to `1`–`100` (Springer Nature OpenAPI limit; API default `10`).
- `HTTP 429` retry: bounded lightweight backoff up to `1x` (respecting `Retry-After` capped at `3.0s`).
- Result parsing:
  - `url` prefers `html`-formatted links in `records[].url[]` (falling back to the first entry or `https://doi.org/{doi}`).
  - `pdf_url` extracts `pdf`-formatted entries (or `.pdf` URLs) from `records[].url[]`.
  - `open_access` reads `openaccess` / `openAccess`, and is `True` when `api_mode == "openaccess"` or `pdf_url` is present.

## MCP Server Status
- No official Springer Nature MCP server exists (`mcp_template=""`).
- External community wrappers exist on GitHub (such as `adarshrkumar/AI-Scholarly-Mode` or `LinXueyuanStdio/academic-mcp`) requiring your `SPRINGER_API_KEY`.
