# HAL Open Science — Official Search API & MCP Reference

- **Base URL:** `https://api.archives-ouvertes.fr/search/` *(Apache Solr JSON; `https://api.hal.science/search/` also returns HTTP 200)*
- **Search API Docs:** https://api.archives-ouvertes.fr/docs/search
- **Official MCP Endpoint:** `https://api.archives-ouvertes.fr/mcp` *(CCSD `CCSDForge/hal-discovery-mcp`, free Streamable HTTP without auth)*
- **Auth:** No API key, account, or email required (100% free).

## Official Parameters & Fields
- `q`, `rows` *(clamped by Sitaka to `1`–`1000`)*, `wt=json`, and `fl` (*field list*).
- Sitaka requests `title_s,authFullName_s,producedDateY_i,publicationDateY_i,doiId_s,journalTitle_s,conferenceTitle_s,bookTitle_s,abstract_s,uri_s,fileMain_s,files_s,openAccess_bool`.
- **Open Access (`openAccess_bool`):** Over 2.5 million HAL `notice` records have `openAccess_bool=false` with no full-text file. Sitaka uses `openAccess_bool` (falling back to `bool(pdf_url)`), rather than hardcoding `True`.
- **Metadata Fallbacks:** `venue` checks `journalTitle_s` → `conferenceTitle_s` → `bookTitle_s`; `year` checks `producedDateY_i` → `publicationDateY_i`; `pdf_url` checks `fileMain_s` → first element of `files_s`.

## MCP & External Ecosystem
- **Official CCSD MCP (`hal-mcp`):** Ready-to-use template at `mcp/hal-mcp.json` (`https://api.archives-ouvertes.fr/mcp`), installable via Stage 4 of the wizard (`sitaka-research setup` -> `[6] hal-mcp`).
- **External Reference:** `noesya/hal_openscience` is a *Ruby gem wrapper* for the HAL API (not Python/MCP; Sitaka uses native `httpx` + official CCSD MCP).
