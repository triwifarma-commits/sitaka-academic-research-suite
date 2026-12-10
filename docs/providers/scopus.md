# Scopus / Elsevier — Official API Reference

- **Developer Portal & Create API Key:** https://dev.elsevier.com/ (klik *My API Key* → *Create API Key*)
- **API Docs Overview:** https://dev.elsevier.com/api_docs.html
- **Authentication API (WADL):** https://dev.elsevier.com/documentation/AuthenticationAPI.wadl
- **ScienceDirect Search API (WADL):** https://dev.elsevier.com/documentation/ScienceDirectSearchAPI.wadl
- **Article Retrieval API (WADL):** https://dev.elsevier.com/documentation/ArticleRetrievalAPI.wadl
- **Article Metadata API (WADL):** https://dev.elsevier.com/documentation/ArticleMetadataAPI.wadl

## Authentication
- Header wajib: `X-ELS-APIKey: <SCOPUS_API_KEY>` dan `Accept: application/json`
- Env variable di Sitaka: `SCOPUS_API_KEY`
- Endpoint pencarian di Sitaka: `GET https://api.elsevier.com/content/search/scopus?query=TITLE-ABS-KEY(...)`

## Catatan Akses
- Key gratis dari `dev.elsevier.com` memberi akses metadata standar (Scopus Search view `STANDARD`).
- Akses full abstract / ScienceDirect full-text membutuhkan jaringan institusi (IP kampus) atau `X-ELS-Insttoken` dari Elsevier.
