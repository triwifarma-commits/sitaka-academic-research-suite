# arXiv — Official API Reference

- **Base URL:** `https://export.arxiv.org/api/query`
- **API User Manual:** https://info.arxiv.org/help/api/user-manual.html
- **API Basics & Terms:** https://info.arxiv.org/help/api/
- **Auth:** No API key, account, or email required (100% free).
- **MCP Templates in Sitaka:** `mcp/arxiv-mcp.json` (`arxiv-mcp-server` via `uvx`, requires Python 3.11+) and alternative `mcp/paper-search-mcp.json`.

## Official Rate Limits & Pagination
- **3-Second Rule:** Maximum **1 request every 3 seconds** (applies collectively per client/IP).
- **Pagination:** Use `start` and `max_results` (recommended up to 2,000 per fetch; hard cap of 30,000 results per query).
- **Retry:** `ArxivProvider` in Sitaka enforces the delay between consecutive requests and performs lightweight retries on HTTP `429`/`503`.

## Query Syntax (`search_query`)
- **Field Prefixes:** `all:` (all fields), `ti:` (title), `au:` (author), `abs:` (abstract), `cat:` (category), `co:` (comment), `jr:` (journal ref), `rn:` (report number), `id:` (arXiv ID).
- **Boolean Operators (Uppercase):** `AND`, `OR`, `ANDNOT`.
- If a query does not already use arXiv prefixes/operators, Sitaka wraps it as `all:<query>`; if it already includes prefixes/operators (e.g., `ti:attention AND au:vaswani`), it is forwarded verbatim.
