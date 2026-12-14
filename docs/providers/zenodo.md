# Zenodo — Official API Reference

- **Base URL:** `https://zenodo.org/api/records`
- **Create Personal Access Token (Direct):** https://zenodo.org/account/settings/applications/tokens/new/
- **REST API Docs:** https://developers.zenodo.org/#rest-api
- **Access Links OpenCollection Spec:** https://artifacts.apis.io/zenodo/collections/zenodo-access-api.opencollection.json
- **Sandbox:** https://sandbox.zenodo.org

## Authentication & Rate Limits
- Public search (`GET /api/records`) **works without a token** (max `size=25`, global 60 req/min & 2,000 req/hr; search endpoint 30 req/min).
- With a **Personal Access Token** (`ZENODO_ACCESS_TOKEN`):
  - Sent via header `Authorization: Bearer <ACCESS_TOKEN>`.
  - Max `size=100` per page, global limit increases to 100 req/min (5,000 req/hr).
  - Live validation in `sitaka-research setup` calls `GET /api/user/records?size=1` with a 20-second timeout.
- **Custom `User-Agent` Strongly Recommended** (e.g., `SitakaResearch/1.0 (+https://zenodo.org)`) to avoid being blocked as a generic HTTP client.

## Sitaka Behavior
- **45-Second Timeout:** Zenodo servers frequently take 7–25+ seconds to respond (especially unauthenticated or on certain records), so `ZenodoProvider` uses `timeout=45.0`.
- **Record Scope & Parser:** Searches all default record types (publications, datasets, software, posters, etc.), strips HTML from `metadata.description` into `abstract`, extracts `pdf_url` from `.pdf` files when `access_right == "open"`, and populates `venue` from `journal.title`/`meeting.title` (falling back to `"Zenodo"`).
- **MCP:** No official CERN/Zenodo MCP server exists. External community options exist (`cyanheads/zenodo-mcp-server`, `MSKazemi/mcp-zenodo`, `OpenCodice-Research/zenodo-mcp`).

## How to Obtain a Token
1. Sign in or register at https://zenodo.org/login/?next=%2Faccount%2Fsettings%2Fapplications%2Ftokens%2Fnew%2F
2. Enter a token name (e.g., `sitaka-research`).
3. For search-only use, default scopes are sufficient (`deposit:write` & `deposit:actions` are only needed for uploading/publishing).
4. Copy the token into `ZENODO_ACCESS_TOKEN` in `.env`.
