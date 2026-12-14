# Crossref — Official API Reference

- **Base URL:** `https://api.crossref.org/works` (or `/v1/works`)
- **Access & Authentication Docs:** https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/
- **Metadata Plus Keys (Paid):** https://www.crossref.org/documentation/metadata-plus/metadata-plus-keys/
- **Manage Metadata Plus Keys:** https://manage.crossref.org/keys
- **Metadata Plus Snapshots:** https://www.crossref.org/documentation/metadata-plus/metadata-plus-snapshots/
- **API Versioning:** https://www.crossref.org/documentation/retrieve-metadata/api-versioning/
- **Text & Data Mining:** https://www.crossref.org/documentation/retrieve-metadata/text-and-data-mining/

## Tiers & Authentication

| Tier | Auth Method | When to Use |
|---|---|---|
| **Public** | No auth | Quick one-off tests |
| **Polite (Recommended, Free)** | `mailto` query param + `User-Agent` header | Default research & scripts (no account signup needed) |
| **Metadata Plus (Paid)** | Header `crossref-api-key: Bearer YOUR_API_KEY` | Production apps needing high rate limits / snapshots |

## Env Variables in Sitaka
- `CROSSREF_EMAIL` *(Free, recommended)* — sent via `?mailto=...` and `User-Agent: SitakaResearch/1.0 (mailto:...)`.
- `CROSSREF_PLUS_API_KEY` *(Optional, paid)* — sent via header `crossref-api-key: Bearer <KEY>`.
- `CROSSREF_MODE` *(Optional, default `auto`)* — `auto` (uses Metadata Plus when key is set, else Polite Pool), `polite` (forces free Polite Pool), or `plus` (requires Metadata Plus key).

## Important Notes
- The free Crossref REST API **does not require an API key** — simply set your email in `CROSSREF_EMAIL`.
- Always include the `Bearer ` prefix in the Metadata Plus header (omitting `Bearer` returns `401`).
- Do not confuse with *Similarity Check / iThenticate* API keys or the *Legacy OpenURL `pid`*.

## MCP Integration
- Crossref does not provide an official organization MCP server. Sitaka maps Crossref to `mcp/paper-search-mcp.json` (`search_crossref`, `get_crossref_paper_by_doi`, download/read) via `uvx`.
- For paid **Metadata Plus (`CROSSREF_PLUS_API_KEY`)** access, use the `sitaka-research` CLI engine, which sends the `crossref-api-key: Bearer <KEY>` header.
