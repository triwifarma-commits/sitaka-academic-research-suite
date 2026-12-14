# OpenCitations — Official API Reference

- **API Portal:** https://api.opencitations.net/
- **OpenCitations Index v2 (Citations & References):** https://api.opencitations.net/index/v2 (`https://api.opencitations.net/index/v2/citation-count/doi:<doi>`)
- **OpenCitations Meta v1 (Bibliographic Metadata):** https://api.opencitations.net/meta/v1 (`metadata/doi:<doi>`)
- **OpenCitations SKG-IF v1 (JSON-LD Knowledge Graph):** https://api.opencitations.net/skg-if/v1
- **Free Access Token (Optional):** https://opencitations.net/accesstoken
- **Bulk Data Dumps:** https://download.opencitations.net
- **Official GitHub Repositories:**
  - `opencitations/api` (https://github.com/opencitations/api.git): Python-based REST API backend & specification for OpenCitations datasets.
  - `opencitations/oc_api` (https://github.com/opencitations/oc_api.git): Web portal/service (`api.opencitations.net`).

## Authentication, Rate Limits & Sitaka Behavior
- **100% Free Without Login / Without Token:** Standard rate limit of **180 requests / minute per IP**.
- **Optional Token (`OPENCITATIONS_ACCESS_TOKEN`):** Can be requested free via email at https://opencitations.net/accesstoken; when set in `.env`, Sitaka sends it via the `authorization` header.
- **Dual Role in Sitaka:**
  1. **Phase-2 Citation Enricher (`search_all`):** Automatically enriches `citations` via `/index/v2/citation-count/doi:<doi>` for Phase-1 results missing a citation count.
  2. **Direct DOI Lookup (`--providers opencitations`):** When invoked directly with a DOI query (e.g., `10.1371/journal.pone.0237749` or `https://doi.org/...`), Sitaka combines metadata from `/meta/v1/metadata/doi:<doi>` (title, authors cleaned of `[omid:...]` tags, year, venue/publisher) with citation counts from `/index/v2/citation-count/doi:<doi>`.
- Handles DOI normalization (`_extract_doi`) and lightweight `HTTP 429`/`503` retries (max `1x`).

## MCP Server Status
- No official OpenCitations MCP server exists (`mcp_template=""`).
- External community options are available on GitHub (`pipeworx-io/mcp-opencitations` / `@pipeworx/mcp-opencitations`).
