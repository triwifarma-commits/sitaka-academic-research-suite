# All 25 Provider Docs & MCP

All 25 providers (plus the **SUPP.AI** biomedical module, **Maktabah al-Shamela** classical texts, and the interactive **Setup Wizard MCP App**) are also available through the built-in unified stdio MCP server [`../mcp/sitaka-mcp.json`](../mcp/sitaka-mcp.json) (`sitaka-research mcp`).

## 25-Provider Documentation & MCP Mapping

| # | Provider | Tier | Provider Doc | Dedicated / Companion MCP |
|---:|---|---|---|---|
| 1 | **OpenAlex** | `free` | [openalex.md](providers/openalex.md) | [openalex-mcp.json](../mcp/openalex-mcp.json) |
| 2 | **Crossref** | `free` | [crossref.md](providers/crossref.md) | [paper-search-mcp.json](../mcp/paper-search-mcp.json) |
| 3 | **arXiv** | `free` | [arxiv.md](providers/arxiv.md) | [arxiv-mcp.json](../mcp/arxiv-mcp.json) *(alt: [paper-search-mcp.json](../mcp/paper-search-mcp.json))* |
| 4 | **Unpaywall** | `free` | [unpaywall.md](providers/unpaywall.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 5 | **Europe PMC** | `free` | [europe_pmc.md](providers/europe_pmc.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 6 | **DOAJ** | `free` | [doaj.md](providers/doaj.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 7 | **DBLP** | `free` | [dblp.md](providers/dblp.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 8 | **OpenAIRE** | `free` | [openaire.md](providers/openaire.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 9 | **ERIC** | `free` | [eric.md](providers/eric.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 10 | **HAL Open Science** | `free` | [hal.md](providers/hal.md) | [hal-mcp.json](../mcp/hal-mcp.json) |
| 11 | **Zenodo** | `free` | [zenodo.md](providers/zenodo.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 12 | **bioRxiv / medRxiv** | `free` | [biorxiv.md](providers/biorxiv.md) | [paper-search-mcp.json](../mcp/paper-search-mcp.json) |
| 13 | **PubMed / NCBI** | `free` | [pubmed.md](providers/pubmed.md) | [pubmed-mcp.json](../mcp/pubmed-mcp.json) |
| 14 | **Semantic Scholar** | `free` | [semantic_scholar.md](providers/semantic_scholar.md) | [paper-search-mcp.json](../mcp/paper-search-mcp.json) |
| 15 | **CORE** | `free_key` | [core.md](providers/core.md) | [paper-search-mcp.json](../mcp/paper-search-mcp.json) |
| 16 | **NASA ADS / SciX** | `free_key` | [nasa_ads.md](providers/nasa_ads.md) | [scix-mcp.json](../mcp/scix-mcp.json) |
| 17 | **Scopus (Elsevier)** | `free_key` | [scopus.md](providers/scopus.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 18 | **Springer Nature** | `commercial` | [springer_nature.md](providers/springer_nature.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 19 | **IEEE Xplore** | `commercial` | [ieee_xplore.md](providers/ieee_xplore.md) | [paper-search-mcp.json](../mcp/paper-search-mcp.json) |
| 20 | **Google Scholar (SerpAPI)** | `commercial` | [google_scholar.md](providers/google_scholar.md) | [serpapi-mcp.json](../mcp/serpapi-mcp.json) |
| 21 | **Web of Science (Clarivate)** | `commercial` | [wos.md](providers/wos.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 22 | **DataCite** | `free` | [datacite.md](providers/datacite.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 23 | **PLOS** | `free` | [plos.md](providers/plos.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |
| 24 | **PubMed Central (PMC OA)** | `free` | [pmc.md](providers/pmc.md) | [pubmed-mcp.json](../mcp/pubmed-mcp.json) |
| 25 | **OpenCitations** | `free` | [opencitations.md](providers/opencitations.md) | — *(via [sitaka-mcp.json](../mcp/sitaka-mcp.json))* |

---

## Summary of 10 MCP Templates (`mcp/`)

| Template | Server | Transport | Coverage | Env / Prerequisites |
|---|---|---|---|---|
| [sitaka-mcp.json](../mcp/sitaka-mcp.json) | `sitaka-mcp` *(built-in)* | Local stdio (`sitaka-research mcp`) | All 25 providers + SUPP.AI + Shamela + DOI/ID Verification + Citations + Setup Wizard UI | `.env` auto-loaded; Python 3.10+ |
| [pubmed-mcp.json](../mcp/pubmed-mcp.json) | `aeghnnsw/pubmed-mcp` | Local stdio (isolated venv, `mcp<2`) | PubMed & PMC OA | `NCBI_EMAIL`, `NCBI_API_KEY` *(optional)*; `git` |
| [arxiv-mcp.json](../mcp/arxiv-mcp.json) | `arxiv-mcp-server` | `uvx arxiv-mcp-server==0.8.2` stdio (`--storage-path`) | arXiv search + PDF read | Free; `uv`/`uvx`, Python 3.11+ |
| [paper-search-mcp.json](../mcp/paper-search-mcp.json) | `paper-search-mcp` | `uvx --with "mcp<2" paper-search-mcp==0.1.4` stdio | arXiv, PubMed, bioRxiv/medRxiv, S2, Crossref, CORE, IEEE | `SEMANTIC_SCHOLAR_API_KEY`, `CORE_API_KEY`, `IEEE_API_KEY` *(optional)*; `uv`/`uvx` |
| [serpapi-mcp.json](../mcp/serpapi-mcp.json) | `serpapi-mcp` | Remote Streamable HTTP | Google Scholar (SerpAPI) | `SERPAPI_API_KEY` |
| [openalex-mcp.json](../mcp/openalex-mcp.json) | `openalex-mcp` | Remote Streamable HTTP + OAuth 2.1 | OpenAlex | OpenAlex OAuth 2.1 account |
| [hal-mcp.json](../mcp/hal-mcp.json) | `hal-mcp` | Remote Streamable HTTP | HAL Open Science | Free without auth |
| [scix-mcp.json](../mcp/scix-mcp.json) | `scix-mcp` | `npx -y scix-mcp@1.1.0` stdio | NASA ADS / SciX | `SCIX_API_TOKEN` (`NASA_ADS_API_KEY`); Node.js (`npx`) |
| [shamela-mcp.json](../mcp/shamela-mcp.json) | `shamela-mcp` | Remote Streamable HTTP | Maktabah al-Shamela (`https://mcp.shamela.ws`, 8,000+ classical Arabic & Islamic texts) | Free without auth |
| [mendeley-mcp.json](../mcp/mendeley-mcp.json) | `mendeley-mcp` | Local stdio (isolated venv, `mendeley-mcp==0.9.0`) | Personal Mendeley library | Mendeley OAuth login; Python 3.10+ |

---

## Related Guides
- [API Keys & Access Classification](API_KEYS_GUIDE.md)
- [Engine Architecture](ARCHITECTURE.md)
- [MCP Setup & Configuration Notes](../mcp/README.md)
