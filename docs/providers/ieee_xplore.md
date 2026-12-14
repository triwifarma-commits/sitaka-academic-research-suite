# IEEE Xplore — Official API Reference

- **Developer Portal & Getting Started:** https://developer.ieee.org/ (`getting_started`: https://developer.ieee.org/getting_started)
- **Quick Start Guide & Docs:** https://developer.ieee.org/Quick_Start_Guide
- **Chargeable Full-Text Requests:** https://developer.ieee.org/Chargeable_Full_Text_Requests
- **Metadata Search Endpoint (Used by Sitaka):**
  `GET https://ieeexploreapi.ieee.org/api/v1/search/articles?querytext=...&max_records=10&apikey=<IEEE_API_KEY>`

## Registration Flow & Key Requirements
1. Create an IEEE Xplore developer account at https://developer.ieee.org/ and confirm your email.
2. Submit an API Key request with an **application description** and **organization website URL** (**only 1 API Key per application**).
3. **Manual Review:** Keys are issued manually during US business hours (**8 a.m.–5 p.m. ET, Mon–Fri**) and require approval depending on the application type.
4. Once active, quota & usage can be monitored under **My Account** or tested via the *Dynamic Query Tool*.
5. **For independent researchers without an organization email/affiliation:** You can skip `IEEE_API_KEY` and rely on the bundled free providers (such as **OpenAlex**, **Crossref**, **arXiv**, **DBLP**, and **OpenAIRE**).

## Authentication, Limits & Sitaka Behavior
- Required query parameter: `apikey=<IEEE_API_KEY>` (`IEEE_API_KEY` in `.env`).
- `max_records` is automatically clamped by Sitaka to `1`–`200` (API default `25`, official max `200`).
- Lightweight `HTTP 429` retry up to `1x` (respecting `Retry-After` capped at `3.0s`).
- Result parsing:
  - `open_access` reads `access_type` / `accessType` (`"Open Access"` or `"Ephemera"` → `True`; `"Locked"` → `False`).
  - `url` uses `html_url` with fallback to `https://ieeexplore.ieee.org/document/{article_number}` or `https://doi.org/{doi}`.
  - `citations` uses `_safe_count(citing_paper_count)`.
- **Chargeable Full-Text Requests:** Paid full-text retrieval requires coordination with an *IEEE sales representative* and a separate *authorization key* to mint dynamic tokens (`article_number`). Sitaka only calls the metadata search endpoint to prevent unexpected charges.

## MCP Server
- **Template in Sitaka:** `mcp/paper-search-mcp.json` (`mcp_template="mcp/paper-search-mcp.json"`, maps `${IEEE_API_KEY}`).
- **IEEE-Specific Community Option:** `danieltyukov/ieee-mcp` (`ieee-xplore-mcp` on GitHub, supporting search, citations, and institutional proxy access).
