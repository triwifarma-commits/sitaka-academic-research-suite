# NASA ADS / SciX (Science Explorer) — Official API & MCP Reference

> **WARNING:** Do not confuse with `https://api.nasa.gov/` (the NASA Open APIs portal for APOD, Asteroids, and satellite imagery). **SciX / NASA ADS** is the scholarly literature portal (astrophysics, physics, Earth science, and general science) operated by Harvard-Smithsonian.

- **Primary Base URL (SciX, Recommended):** `https://api.scixplorer.org/v1/search/query`
- **Legacy Mirror (NASA ADS):** `https://api.adsabs.harvard.edu/v1/search/query` *(selectable via `NASA_ADS_BASE_URL=adsabs` if needed)*
- **SciX API Guide:** https://scixplorer.org/scixhelp/api-scix/
- **SciX Rate Limits:** https://scixplorer.org/scixhelp/policies-scix/rate-limits
- **Generate API Token:** https://scixplorer.org/user/settings/token (or https://ui.adsabs.harvard.edu/user/settings/token)
- **Developer Docs:** https://github.com/adsabs/adsabs-dev-api/blob/master/README.md
- **Official MCP Server:** https://github.com/adsabs/scix-mcp (`npx scix-mcp`, template `mcp/scix-mcp.json`)

## Authentication & Rate Limits
- Header: `Authorization: Bearer <NASA_ADS_API_KEY>`
- Env variables in Sitaka:
  - `NASA_ADS_API_KEY` — free token from SciX / ADS.
  - `NASA_ADS_BASE_URL` *(optional)* — defaults to `https://api.scixplorer.org/v1/search/query` (accepts `scixplorer`, `adsabs`, or a full URL).
- Default Search API quota: **5,000 requests/day** (monitored via `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` headers).

## Sitaka Behavior & Official MCP
- `NASAADSProvider` requests `fl=title,author,year,doi,pub,abstract,citation_count,bibcode,esources,property` (`rows` clamped to `1`–`2000`), builds `pdf_url` via `{web_host}/link_gateway/{bibcode}/{EPRINT_PDF|ADS_PDF|PUB_PDF}`, and detects `open_access` from `property` (`OPENACCESS`).
- **Official MCP (`scix-mcp`):** Template `mcp/scix-mcp.json` runs `npx -y scix-mcp` (requires Node.js/`npx`) and maps `SCIX_API_TOKEN` from your `NASA_ADS_API_KEY` via Stage 4 of the wizard (`[7] scix-mcp`).
