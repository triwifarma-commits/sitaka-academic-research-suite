# Semantic Scholar (Ai2) — Official API Reference

- **API Overview & Request Key:** https://www.semanticscholar.org/product/api
- **Sign In / Create Free Account:** https://www.semanticscholar.org/sign-in
- **API Documentation:** https://api.semanticscholar.org/api-docs/
- **API Tutorial:** https://www.semanticscholar.org/product/api/tutorial
- **Datasets API (S2AG):** https://api.semanticscholar.org/api-docs/datasets
- **Related Ai2 Tool (Biomedical):** https://supp.ai/ (interaksi suplemen & obat)

## 1. Graph API (Digunakan di Sitaka Provider `#14`)
- **Mode Gratis (Tanpa Key):** `SEMANTIC_SCHOLAR_MODE=auto` atau `public` mengakses *public shared pool* tanpa `x-api-key` (berbagi kuota global `1000 requests/second` untuk seluruh pengguna anonim; dapat mengalami *throttling* / `429` saat trafik padat).
- **Mode Dedicated Key (Prioritas Email Institusi/Organisasi):** Pengajuan `SEMANTIC_SCHOLAR_API_KEY` di https://www.semanticscholar.org/product/api#api-key memberikan rate limit awal dedikasi **1 RPS** pada seluruh endpoint dan dikirim via email (formulir memprioritaskan institusi akademik/riset, organisasi nirlaba, dan pemerintah). Kirim lewat header `x-api-key: <SEMANTIC_SCHOLAR_API_KEY>`.
- **Relevance Search:** `GET https://api.semanticscholar.org/graph/v1/paper/search` (`query`, `limit`, `offset`, `fields`)
- **Bulk Search (Advanced Operators):** `GET https://api.semanticscholar.org/graph/v1/paper/search/bulk` (`query`, `token`, `fields`)
  - Mendukung operator boolean pada API bulk: `((cloud computing) | virtualization) +security`, exact phrase `"red blood cell"`, prefix `fish*`, fuzzy `bugs~3`, proximity `"blue lake" ~3`.
  - Di Sitaka, jika query mengandung operator (`|`, `+`, `*`, `~`), provider otomatis memakai endpoint `/paper/search/bulk` (tanda `-` sengaja tidak memicu mode bulk agar query berhubung seperti `COVID-19` atau `fine-tuning` tetap menggunakan relevance search).

## 2. Datasets API (S2AG — Bulk Offline Corpus)
Untuk unduh dataset penuh (multi-GB JSONL di S3, 11 dataset termasuk `papers`, `abstracts`, `authors`, `citations`, `embeddings-specter_v1`, `embeddings-specter_v2`, `paper-ids`, `publication-venues`, `s2orc`, `s2orc_v2`, `tldrs`):
- `GET https://api.semanticscholar.org/datasets/v1/release/` — daftar tanggal release *(gratis tanpa key)*
- `GET https://api.semanticscholar.org/datasets/v1/release/latest` — daftar dataset pada release terbaru *(gratis tanpa key)*
- `GET https://api.semanticscholar.org/datasets/v1/release/{release_id}/dataset/{dataset_name}` — pre-signed S3 download links *(wajib `x-api-key`, HTTP 401 tanpa key)*
- `GET https://api.semanticscholar.org/datasets/v1/diffs/{start}/to/{end}/{dataset_name}` — incremental update & delete files *(wajib `x-api-key`)*

## 3. SUPP.AI (Modul Biomedis Sitaka `sitaka-research supp-ai`)
- https://supp.ai/ — mesin pencari & REST API gratis tanpa key (`https://supp.ai/docs/api`, lisensi **CC BY-NC 4.0**) berisi 2.044 suplemen, 2.866 obat, dan 59.096 interaksi dari literatur biomedis Ai2.
- Di Sitaka, gunakan `sitaka-research supp-ai "<agen>" [--with "<agen2>"] [--json]` (memakai Live REST API secara default, atau index SQLite lokal otomatis bila `SUPP_AI_DATA_DIR` mengarah ke folder ekstrak snapshot seperti `20211020_01`).
