# PubMed Central (PMC) — Official API & MCP Reference

- **PMC Developers Portal:** https://pmc.ncbi.nlm.nih.gov/tools/developers/
- **E-Utilities Book (`NBK25501`):** https://www.ncbi.nlm.nih.gov/books/NBK25501/
- **NCBI Developer APIs:** https://www.ncbi.nlm.nih.gov/home/develop/api/
- **API Key Account (Optional, 3 → 10 req/s):** https://account.ncbi.nlm.nih.gov/settings/

## 1. Sitaka `PubMedCentralProvider` CLI Behavior
- **Free Without Key:** Uses `esearch.fcgi` + `efetch.fcgi` (`db=pmc`, `retmode=xml`, `tool=SitakaResearch`) at `https://eutils.ncbi.nlm.nih.gov/entrez/eutils`.
- **Rate Limits:** **3 req/s** free without a key; **10 req/s** when `NCBI_API_KEY` is set (plus `NCBI_EMAIL` for E-utilities compliance).
- **JATS XML Parsing:** Extracts full `abstract` from `<abstract>`, `title`, authors (`contrib-group/contrib`), journal (`journal-title`), year (`pub-date/year`), `doi`, article URL (`https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/`), and `pdf_url` (`https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/`).
- `retmax` is clamped to `1–1000` with lightweight `429`/`503` retry (max `1x`).

## 2. Official PMC Companion APIs & Bulk Datasets
- **PMC OAI-PMH:** `https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/` (docs: https://pmc.ncbi.nlm.nih.gov/tools/oai/)
- **BioC Full-Text OA API (XML/JSON):** `https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi` (docs: https://www.ncbi.nlm.nih.gov/research/bionlp/APIs/BioC-PubMed/)
- **PMC ID Converter (PMCID/PMID/DOI):** `https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/`
- **Literature Citation Exporter (MEDLINE/RIS):** `https://pmc.ncbi.nlm.nih.gov/api/ctxp/`
- **PubMed / PMC Bulk Download:** https://pubmed.ncbi.nlm.nih.gov/download/

> **PMC Compliance Note:** Automated/systematic retrieval of PMC content is only permitted through the **PMC Cloud Service, PMC OAI-PMH, E-Utilities, and BioC API**.

## 3. MCP Server Integration (`pubmed-mcp`)
- **Template in Sitaka:** `mcp/pubmed-mcp.json` (`mcp_template="mcp/pubmed-mcp.json"`).
- **Official Community Repo:** https://github.com/aeghnnsw/pubmed-mcp.git (`https://mcpservers.org/servers/aeghnnsw/pubmed-mcp`).
- **Primary Tools:** `search_articles`, `download_article` (downloads PMC OA PDF/full-text), `download_articles_batch`, `get_article_summaries`.
- **Automated Setup:** Run `sitaka-research setup` → Stage 4 → `[1] pubmed-mcp` (automatically wires `NCBI_API_KEY` and `NCBI_EMAIL`).
