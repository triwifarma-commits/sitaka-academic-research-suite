# bioRxiv / medRxiv — Official API & MCP Reference

- **Base URL:** `https://api.biorxiv.org` (primary details endpoint: `https://api.biorxiv.org/details/biorxiv`)
- **Details Endpoint:** `https://api.biorxiv.org/details/[server]/[interval]/[cursor]` (`server`: `biorxiv` or `medrxiv`)
- **DOI Lookup Endpoint:** `https://api.biorxiv.org/details/[server]/[DOI]/na/json`
- **API Docs:** https://api.biorxiv.org/
- **Auth:** No API key, registration, or email required (100% free).

## Limitations & Sitaka Behavior
- The official CSHL API returns blocks of **30 preprints per cursor** over a date range and **does not provide a keyword search endpoint**.
- `BioRxivProvider` scans a **365-day trailing window** on `biorxiv` then `medrxiv` (up to **3 cursor pages** = `0, 30, 60` per server, stopping early once `limit` is reached), matches all query tokens against `title`/`abstract`, and deduplicates DOIs across versions (`v1`/`v2`).
- Landing URLs (`https://www.{server}.org/content/{doi}v{version}`) and direct PDF URLs (`https://www.{server}.org/content/{doi}v{version}.full.pdf`) are constructed automatically from `doi`, `version`, and `server`.
- For keyword search across the **full historical archive** of bioRxiv/medRxiv, use the `europe_pmc` provider (`SRC:PPR`) or `mcp/paper-search-mcp.json`.

## MCP Integration
- Included in `mcp/paper-search-mcp.json` (`paper-search-mcp`, which supports searching bioRxiv & medRxiv).
