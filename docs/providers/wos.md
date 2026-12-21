# Web of Science (Clarivate) & InCites — Official API Reference

> **WARNING:** **Web of Science API Expanded** and **InCites Document Level Metrics API** require a **paid Clarivate license / institutional contract**. For individual evaluation without a WoS subscription, Clarivate offers the **Web of Science Starter API (Free Trial Plan, 50 req/day)**.

## 1. Web of Science API Expanded (`WOS_API_MODE=expanded`, default)
- **Developer Portal & Docs:** https://developer.clarivate.com/apis/wos
- **Swagger / OpenAPI Spec:** https://developer.clarivate.com/apis/wos/swagger
- **Primary Endpoint:** `GET https://api.clarivate.com/api/wos`
- **Auth Header:** `X-ApiKey: <WOS_API_KEY>`
- **Swagger Parameters:** `databaseId=WOK` (`WOS`, `BCI`, `MEDLINE`, `PPRN`, etc.; `WOK` = all databases), `usrQuery=TS=(...)`, `count` (`1–100`, default `10`), `firstRecord=1`, `optionView` (`FR` Full Record / `SR` Short Record without consuming FR quota / `FS` Custom Field Selection).
- **Clarivate License Tiers:**
  - *Standard:* Basic (2 req/s, 50k/yr), Intermediate (2 req/s, 250k/yr), Advanced (3 req/s, 1M/yr), Premium (5 req/s, 3M/yr).
  - *Essentials:* Essentials 1 (3 req/s, 30k/day, 1M/mo), Essentials 2 (3 req/s, 10k/day, 500k/mo), Essentials 3 (2 req/s, 5k/day, 100k/mo).

## 2. Web of Science Starter API (`WOS_API_MODE=starter`)
- **Developer Portal & Docs:** https://developer.clarivate.com/apis/wos-starter
- **Swagger / OpenAPI Spec:** https://developer.clarivate.com/apis/wos-starter/swagger
- **Primary Endpoint:** `GET https://api.clarivate.com/apis/wos-starter/v1/documents` (`/v2` also available)
- **Swagger Parameters:** `db=WOS` (or `WOK`, `MEDLINE`, etc.), `q=TS=(...)`, `limit` (`1–50`, default `10`), `page=1`.
- **Access Tiers:**
  - *Free Trial Plan:* Open to anyone without a WoS subscription (**50 req/day**, no `times cited`).
  - *Free Institutional Member Plan:* Up to **5,000 req/day** + `times cited` (for WoS subscribing institutions).
  - *Free Institutional Integration Plan:* Up to **20,000 req/day** (requires institutional admin approval).

## 3. InCites Document Level Metrics API (Companion API)
- **Developer Portal:** https://developer.clarivate.com/apis/incites
- **Purpose:** Article-level benchmarking indicators & citation metrics based on the Web of Science Core Collection.
- **Plan:** *Standard InCites Subscription* (2,000 requests/day, 2 requests/second).
- **Integration:** Use the `UID` / `DOI` from Web of Science search results for InCites metric analysis.

## 4. Sitaka Behavior & MCP Status
- `WOS_DATABASE_ID` sets `databaseId` (Expanded) or `db` (Starter); it defaults to `WOK` in `expanded` mode and `WOS` in `starter` mode.
- Plain queries are automatically wrapped in `TS=(...)`, while queries already containing WoS field tags (e.g., `TI=(...)`, `AU=(...)`, `DO=(...)`) are forwarded verbatim without double-wrapping.
- `count` (Expanded) is automatically clamped to `1–100`; `limit` (Starter) is automatically clamped to `1–50`; lightweight `HTTP 429` retry (max `1x`).
- **MCP:** No official Clarivate MCP server exists (`mcp_template=""`). External community options are available on GitHub (`openags/paper-search-mcp` with `search_wos` for Starter API, and `cookjohn/wos-skills` via Chrome DevTools MCP).
