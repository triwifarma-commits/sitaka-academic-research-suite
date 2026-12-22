# OpenAlex — Official API Reference

- **Base URL:** `https://api.openalex.org`
- **Auth / Free API Key:** https://openalex.org/settings/api-key (docs: https://help.openalex.org/api/authentication/)
- **Official MCP Endpoint:** `https://mcp.openalex.org/mcp` (Streamable HTTP + OAuth 2.1, template `mcp/openalex-mcp.json`)
- **Quickstart:** https://help.openalex.org/quickstart/
- **Endpoints Index:** https://help.openalex.org/api/endpoints/
- **LLM Quick Reference:** https://help.openalex.org/api/llm-quick-reference/
- **OpenAPI Spec:** https://help.openalex.org/openapi.json
- **License:** CC0 (free to store, display, and redistribute commercially)

## Authentication & Budget
- **Anonymous (No API Key):** free **`$0.10/day`** (~100 keyword searches/day), max **10 req/s**, no cursor paging.
- **Free API Key (`OPENALEX_API_KEY`):** a free account without a credit card at https://openalex.org/settings/api-key raises your budget **10×** to **`$1.00/day`** (~1,000 keyword searches/day or ~10,000 list+filter calls/day), max **30 req/s**, and unlocks cursor paging.
- **Paid / Pay-as-you-go:** optional paid tier above the free daily budget (up to 50 req/s).
- Pass the API key via query parameter `api_key=YOUR_KEY` (or header `Authorization: Bearer YOUR_KEY`).
- Note: The legacy *polite pool* (`mailto=` / `OPENALEX_EMAIL`) is **deprecated** and ignored by OpenAlex; `OPENALEX_EMAIL` is retained only as an optional legacy `.env` setting.

## Official MCP (`openalex-mcp`)
- Sitaka template is at `mcp/openalex-mcp.json` (`https://mcp.openalex.org/mcp`, OAuth 2.1 browser flow to your free or paid OpenAlex account).
- Can be installed automatically via Stage 4 of the wizard (`sitaka-research setup` -> select `[5] openalex-mcp`).
- **Sign in once, inside your AI app** (restart it first), then approve access with a free OpenAlex account in the browser:
  - Antigravity desktop app: Stage 4 automatically configures `openalex-mcp` through Sitaka's built-in POST-only stdio bridge (`sitaka-research openalex-bridge`) to avoid the upstream `GET /mcp` empty SSE stream bug ([ourresearch/openalex-mcp-server#3](https://github.com/ourresearch/openalex-mcp-server/issues/3)). Run `sitaka-research openalex-bridge login` once in a terminal (check status with `sitaka-research openalex-bridge status`, sign out with `sitaka-research openalex-bridge logout`), then restart `openalex-mcp` from **Plugins**.
  - Claude Code: `/mcp` > `openalex-mcp` > **Authenticate**.
  - Codex: `codex mcp login openalex-mcp`. Gemini CLI: `/mcp auth openalex-mcp`. OpenCode: `opencode mcp auth openalex-mcp`.
- The server accepts only this sign-in, not an API key, and runs on the signed-in account's own daily budget. Rotating your OpenAlex API key signs the server out. See the [official connector page](https://help.openalex.org/access/connector/).
- Optional: `sitaka-mcp` already searches OpenAlex without this sign-in.

## Example Request
```bash
curl "https://api.openalex.org/works?filter=publication_year:2024,is_oa:true&per_page=10&api_key=YOUR_KEY"
```

## Key Notes
- Default corpus: 300M+ curated works (`corpus=all` adds ~60% expansion/datasets).
- Use `per_page` (default 25, clamped to `1`–`100` in Sitaka) for pagination.
- Filter by ID (OpenAlex ID, DOI, ORCID, ROR, ISSN) rather than raw name strings.
- All external text fields (title, abstract, affiliation) are unsanitized by OpenAlex — escape output before rendering in HTML/web views.
