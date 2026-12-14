# Semantic Scholar (Ai2) — Official API Reference

- **API Overview & Request Key:** https://www.semanticscholar.org/product/api
- **Sign In / Create Free Account:** https://www.semanticscholar.org/sign-in
- **API Documentation:** https://api.semanticscholar.org/api-docs/
- **API Tutorial:** https://www.semanticscholar.org/product/api/tutorial
- **Datasets API (S2AG):** https://api.semanticscholar.org/api-docs/datasets
- **Related Ai2 Tool (Biomedical):** https://supp.ai/ (supplement & drug interactions)

## 1. Graph API (Used in Sitaka Provider `#14`)
- **Free Mode (No Key):** `SEMANTIC_SCHOLAR_MODE=auto` or `public` accesses the *public shared pool* without `x-api-key` (sharing a global `1,000 requests/second` pool across all anonymous users; prone to throttling / `429` under heavy traffic).
- **Dedicated Key Mode (Institutional/Organization Email Priority):** Requesting `SEMANTIC_SCHOLAR_API_KEY` at https://www.semanticscholar.org/product/api#api-key grants a dedicated **1 RPS** baseline rate limit across all endpoints and is delivered by email (the form prioritizes academic/research, non-profit, and government organizations). Sent via `x-api-key: <SEMANTIC_SCHOLAR_API_KEY>`.
- **Relevance Search:** `GET https://api.semanticscholar.org/graph/v1/paper/search` (`query`, max `limit=100`, `offset`, `fields` including `isOpenAccess`)
- **Bulk Search (Advanced Operators):** `GET https://api.semanticscholar.org/graph/v1/paper/search/bulk` (`query`, `token`, `fields`)
  - Supports boolean operators on the bulk endpoint: `((cloud computing) | virtualization) +security -privacy`, exact phrase `"red blood cell"`, prefix `fish*`, fuzzy `bugs~3`, proximity `"blue lake" ~3`.
  - In Sitaka, queries containing bulk operators (`|`, `+`, `*`, `~`) automatically route to `/paper/search/bulk` (`-` intentionally does not trigger bulk mode so hyphenated terms like `COVID-19` or `fine-tuning` still use relevance search).
- **`429` Resilience, `isOpenAccess` & PDF Fallback:** `SemanticScholarProvider` performs bounded retries (max 2x, ~1.5s delay / `Retry-After`) on `HTTP 429`, reads `isOpenAccess`, and populates `pdf_url` with `https://arxiv.org/pdf/{arxiv_id}.pdf` when `openAccessPdf.url` is missing but `externalIds.ArXiv` is present.
- **MCP Integration:** Included in `mcp/paper-search-mcp.json` (forwards `SEMANTIC_SCHOLAR_API_KEY`). Other community options exist on PyPI (`uvx semantic-scholar-mcp`).

## 2. Datasets API (S2AG — Bulk Offline Corpus)
For full dataset downloads (multi-GB JSONL on S3 across 11 datasets including `papers`, `abstracts`, `authors`, `citations`, `embeddings-specter_v1`, `embeddings-specter_v2`, `paper-ids`, `publication-venues`, `s2orc`, `s2orc_v2`, `tldrs`):
- `GET https://api.semanticscholar.org/datasets/v1/release/` — list release dates *(free without key)*
- `GET https://api.semanticscholar.org/datasets/v1/release/latest` — list datasets in the latest release *(free without key)*
- `GET https://api.semanticscholar.org/datasets/v1/release/{release_id}/dataset/{dataset_name}` — pre-signed S3 download links *(requires `x-api-key`, HTTP 401 without key)*
- `GET https://api.semanticscholar.org/datasets/v1/diffs/{start}/to/{end}/{dataset_name}` — incremental update & delete files *(requires `x-api-key`)*

## 3. SUPP.AI (Sitaka Biomedical Module `sitaka-research supp-ai`)
- https://supp.ai/ — free keyless search engine & REST API (`https://supp.ai/docs/api`, **CC BY-NC 4.0** license) covering 2,044 supplements, 2,866 drugs, and 59,096 interactions from Ai2 biomedical literature.
- In Sitaka, run `sitaka-research supp-ai "<agent>" [--with "<agent2>"] [--json]` (uses the Live REST API by default, or builds an automatic local SQLite index when `SUPP_AI_DATA_DIR` points to an extracted snapshot such as `20211020_01`).
