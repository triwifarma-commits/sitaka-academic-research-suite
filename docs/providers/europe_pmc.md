# Europe PMC — Official API Reference

- **Articles Search Base URL:** `https://www.ebi.ac.uk/europepmc/webservices/rest/search`
- **RESTful Web Service Docs:** https://europepmc.org/RestfulWebService
- **Grants RESTful (Grist) API:** https://europepmc.org/GristAPI (`https://www.ebi.ac.uk/europepmc/GristAPI/rest/get/query=...`)
- **Annotations API:** https://europepmc.org/AnnotationsApi
- **Auth:** No API key, account, or email required (100% free).

## Parameters & Result Types (Articles API)
- **`resultType`:**
  - `idlist` — IDs and sources only.
  - `lite` — compact metadata (no abstract or full-text URLs).
  - `core` *(used by Sitaka)* — full metadata including `abstractText`, `journalInfo`, and `fullTextUrlList`.
- **`format`:** `json`, `xml` (server default), or `dc` (Dublin Core).
- **Sorting:** `sort_cited:y` or `sort_date:y` inside `query` (e.g., `malaria sort_cited:y`), or `sort` parameter (e.g., `P_PDATE_D`, `CITED` + `asc`/`desc`).
- **Companion Endpoints:** `/article/{source}/{id}`, `/{source}/{id}/citations`, `/{source}/{id}/references`, `/{id}/fullTextXML`.

## Grist Grants API (Separate)
- Separate endpoint for research funding grant records (`ga:`, `gid:`, `pi:`, `rorid:`, `aff:`), supporting `resultType=lite|core` and `format=json|xml|cerif` (25 results/page).

## Latency & MCP Notes
- EBI servers (`ebi.ac.uk`) can be slow; Sitaka sets `timeout=45.0` seconds for `EuropePMCProvider` and clamps `pageSize` to `1`–`1000`.
- No official EBI/Europe PMC MCP server exists. For third-party integration, community options include `pyeuropepmc` (PyPI) or `@pipeworx/mcp-europepmc` (npm).
