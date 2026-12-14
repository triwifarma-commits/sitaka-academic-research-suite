# PubMed / NCBI & PMC — Official API & MCP Reference

## 1. PubMed MCP Server (Primary for AI Agents)
- **GitHub Repo:** https://github.com/aeghnnsw/pubmed-mcp.git
- **MCP Directory:** https://mcpservers.org/servers/aeghnnsw/pubmed-mcp
- **Ready-to-Use Config in Repo:** `mcp/pubmed-mcp.json`
- **Automated Setup:** Run `sitaka-research setup` -> Stage 4 -> choose `[1] pubmed-mcp`. The wizard automatically clones the repo into `~/.sitaka/mcp-servers/pubmed-mcp`, creates an isolated venv pinned to `mcp[cli]>=1.4.0,<2` (required because `server.py` imports `mcp.server.fastmcp`), and wires `NCBI_API_KEY` + `NCBI_EMAIL`.

## 2. Sitaka `PubMedProvider` CLI Behavior
- **Free Without Key:** Uses `esearch.fcgi` + `efetch.fcgi` (`db=pubmed`, `retmode=xml`, `tool=SitakaResearch`) at `https://eutils.ncbi.nlm.nih.gov/entrez/eutils` (**3 req/s** free without a key; **10 req/s** with optional `NCBI_API_KEY`).
- **Full Metadata:** `efetch.fcgi` XML populates the full `abstract` (including structured labels), author list, year, journal, `doi`, and an automatic Open Access PDF link (`https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/pdf/`) whenever the article has a PMCID (`ArticleId[@IdType='pmc']`).

## 3. Official NCBI / PMC REST APIs (Official References)
- **API Key Account:** https://account.ncbi.nlm.nih.gov/settings/ (sign in at https://www.ncbi.nlm.nih.gov/account/ → click email/username in top-right → *Account Settings* → *API Key Management*; 1 active key per account)
- **E-Utilities Book:** https://www.ncbi.nlm.nih.gov/books/NBK25501/
- **NCBI Developer Portal:** https://www.ncbi.nlm.nih.gov/home/develop/api/
- **PMC Developers:** https://pmc.ncbi.nlm.nih.gov/tools/developers/
- **PMC OAI-PMH:** `https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/` (https://pmc.ncbi.nlm.nih.gov/tools/oai/)
- **BioC Full-Text OA API:** `https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi` (https://www.ncbi.nlm.nih.gov/research/bionlp/APIs/BioC-PubMed/)
- **PMC ID Converter (PMCID/PMID/DOI):** `https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/`
- **Literature Citation Exporter (MEDLINE/RIS):** `https://pmc.ncbi.nlm.nih.gov/api/ctxp/`
- **PubMed Bulk Download:** https://pubmed.ncbi.nlm.nih.gov/download/

## PMC Compliance Note
Automated retrieval of PMC content is only permitted through the **PMC Cloud Service, PMC OAI-PMH, E-Utilities, and BioC API**.
