# ERIC — Official Search API Reference

- **Base URL:** `https://api.ies.ed.gov/eric/`
- **OpenAPI Spec:** `https://eric.ed.gov/api/eric-api.yaml`
- **API Docs (Swagger UI):** https://eric.ed.gov/?api *(note: web host `eric.ed.gov` requires a browser `User-Agent` header; API endpoint `api.ies.ed.gov/eric/` accepts standard HTTP clients)*
- **Auth:** No API key, registration, or email required (100% free).

## Official Parameters
- `search` — keywords across core fields (`title`, `author`, `source`, `subject`, `description`) or field-specific filters (e.g., `title:"Blended Learning"`, `peerreviewed:T`, `id:ED659153`).
- `format` — `xml` *(server default)*, `json` *(used by Sitaka)*, or `csv`.
- `start` — starting pagination offset.
- `rows` — number of results per request (`1`–`2000`, server default `20`).
- `fields` — list of fields to return. **Important:** if `fields` is omitted, the API returns only *Frequently Used Fields* and hides `source`, `url`, and `e_fulltextauth`.

## Sitaka Behavior
- **Auto-`AND` Queries:** Per `eric-api.yaml`, spaces in plain queries are treated as `OR` unless joined with `AND`. Sitaka automatically joins multi-word plain queries with `AND` (forwarding verbatim if `AND`/`OR`/`NOT`, quotes `"..."`, parentheses, or field prefixes `:` are already present).
- **Full-Text PDF & URL:** Requests `fields=id,title,author,description,publicationdateyear,source,url,e_fulltextauth`. When `e_fulltextauth == 1`, `pdf_url` is set to `https://files.eric.ed.gov/fulltext/{id}.pdf` (`open_access=True`). When `url` is absent, falls back to `https://eric.ed.gov/?id={id}`; when `url` is a DOI link (`dx.doi.org` / `doi.org`), `doi` is also extracted. HTML entities in `title` and `description` are unescaped automatically.
- **MCP:** ERIC/IES does not provide an official MCP server.
