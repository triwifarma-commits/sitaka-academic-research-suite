# PubMed / NCBI & PMC — Official API & MCP Reference

## 1. PubMed MCP Server (Utama untuk AI Agent)
- **GitHub Repo:** https://github.com/aeghnnsw/pubmed-mcp.git
- **MCP Directory:** https://mcpservers.org/servers/aeghnnsw/pubmed-mcp
- **Config Siap Pakai di Repo:** `mcp/pubmed-mcp.json`

### Instalasi Cepat MCP
```bash
git clone https://github.com/aeghnnsw/pubmed-mcp.git
```
Tambahkan konfigurasi dari `mcp/pubmed-mcp.json` ke pengaturan MCP Antigravity / Hermes / Claude Code Anda, lalu isi `NCBI_API_KEY` (opsional, menaikkan rate limit dari 3 req/s ke 10 req/s).

## 2. Official NCBI / PMC REST APIs (Fallback CLI & Data Mining)
- **API Key Account:** https://account.ncbi.nlm.nih.gov/settings/ (login di https://www.ncbi.nlm.nih.gov/account/ → klik email/username di pojok kanan atas → *Account Settings* → *API Key Management*; 1 key aktif per akun)
- **E-Utilities Book:** https://www.ncbi.nlm.nih.gov/books/NBK25501/
- **NCBI Developer Portal:** https://www.ncbi.nlm.nih.gov/home/develop/api/
- **PMC Developers:** https://pmc.ncbi.nlm.nih.gov/tools/developers/
- **PMC OAI-PMH:** `https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/` (https://pmc.ncbi.nlm.nih.gov/tools/oai/)
- **BioC Full-Text OA API:** `https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi` (https://www.ncbi.nlm.nih.gov/research/bionlp/APIs/BioC-PubMed/)
- **PMC ID Converter (PMCID/PMID/DOI):** `https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/`
- **Literature Citation Exporter (MEDLINE/RIS):** `https://pmc.ncbi.nlm.nih.gov/api/ctxp/`
- **PubMed Bulk Download:** https://pubmed.ncbi.nlm.nih.gov/download/

## Catatan Kepatuhan PMC
Pengambilan otomatis konten PMC hanya diizinkan melalui **PMC Cloud Service, PMC OAI-PMH, E-Utilities, dan BioC API**.
