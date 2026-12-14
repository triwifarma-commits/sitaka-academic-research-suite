# DBLP — Official Search API Reference

- **Publication Search Base URL:** `https://dblp.org/search/publ/api` *(used by Sitaka)*
- **Author Search Base URL:** `https://dblp.org/search/author/api`
- **Venue Search Base URL:** `https://dblp.org/search/venue/api`
- **Official API FAQ:** https://dblp.org/faq/How+to+use+the+dblp+search+API.html
- **Query Syntax FAQ:** https://dblp.org/faq/1474589.html
- **Auth:** No API key, account, or email required (100% free).

## Official Parameters
- `q` — search query string (*CompleteSearch*).
- `format` — `xml` (server default), `json` *(used by Sitaka)*, or `jsonp`.
- `h` — max number of hits (default `30`, limit `1000`).
- `f` — starting result index for pagination (0-indexed).
- `c` — max number of *completion terms* (default `10`, limit `1000`; Sitaka sends `c=0` to save bandwidth).

## Query Syntax (*CompleteSearch*)
- **Default Prefix Matching:** each word is treated as a case-insensitive prefix (e.g., `sig` matches both `SIGIR` and `signal`).
- **Exact Word (`$`):** append `$` to the end of a word (`graph$` does not match `graphics`).
- **Boolean:** space = `AND` (`smith neurips 2025`), pipe `|` = `OR` (`graph|network`); diacritic-insensitive (`moller` matches `møller`/`möller`).

## Anti-Bot & MCP Notes
- **HTTP `202` Anti-Bot Gate (Anubis):** the public `dblp.org` endpoint currently frequently returns an `HTTP 202` HTML challenge page (*"Making sure you're not a bot!"*). `DBLPProvider` detects this and safely returns `status="blocked"` without bypassing.
- **MCP:** DBLP does not have an official MCP server. External community options exist: `szeider/mcp-dblp` (`uvx mcp-dblp`, downloads a large local index dump) and `WCL114/dblp-sparql-mcp` (queries `https://sparql.dblp.org/sparql`).
