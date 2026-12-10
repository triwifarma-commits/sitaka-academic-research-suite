# Semantic Scholar (Ai2) — Official API Reference

- **API Overview & Request Key:** https://www.semanticscholar.org/product/api
- **Sign In / Create Free Account:** https://www.semanticscholar.org/sign-in
- **API Documentation:** https://api.semanticscholar.org/api-docs/
- **API Tutorial:** https://www.semanticscholar.org/product/api/tutorial
- **Datasets API (S2AG):** https://api.semanticscholar.org/api-docs/datasets
- **Related Ai2 Tool (Biomedical):** https://supp.ai/ (interaksi suplemen & obat)

## 1. Graph API (Digunakan di Sitaka Provider `#14`)
- **Mode Gratis (Tanpa Key):** `SEMANTIC_SCHOLAR_MODE=auto` atau `public` mengakses public shared pool tanpa `x-api-key` (terbatas rate limit global).
- **Mode Dedicated Key (Wajib Email Institusi):** Pengajuan `SEMANTIC_SCHOLAR_API_KEY` di https://www.semanticscholar.org/product/api mewajibkan **email institusi/organisasi** (email pribadi ditolak). Kirim lewat header `x-api-key: <SEMANTIC_SCHOLAR_API_KEY>`.
- **Relevance Search:** `GET https://api.semanticscholar.org/graph/v1/paper/search` (`query`, `limit`, `offset`, `fields`)
- **Bulk Search (Advanced Operators):** `GET https://api.semanticscholar.org/graph/v1/paper/search/bulk` (`query`, `token`, `fields`)
  - Mendukung operator boolean pada API bulk: `((cloud computing) | virtualization) +security`, exact phrase `"red blood cell"`, prefix `fish*`, fuzzy `bugs~3`, proximity `"blue lake" ~3`.
  - Di Sitaka, jika query mengandung operator (`|`, `+`, `*`, `~`), provider otomatis memakai endpoint `/paper/search/bulk` (tanda `-` sengaja tidak memicu mode bulk agar query berhubung seperti `COVID-19` atau `fine-tuning` tetap menggunakan relevance search).

## 2. Datasets API (S2AG — Bulk Offline Corpus)
Untuk unduh dataset penuh (multi-GB JSONL di S3) & incremental diffs:
- `GET https://api.semanticscholar.org/datasets/v1/release/` — daftar tanggal release
- `GET https://api.semanticscholar.org/datasets/v1/release/latest` — daftar dataset (`papers`, `abstracts`, `authors`, `publicationVenues`)
- `GET https://api.semanticscholar.org/datasets/v1/release/{release_id}/dataset/{dataset_name}` — pre-signed download links *(butuh `x-api-key`)*
- `GET https://api.semanticscholar.org/datasets/v1/diffs/{start}/to/{end}/{dataset_name}` — incremental update & delete files *(butuh `x-api-key`)*

## 3. SUPP.AI (Referensi Tambahan)
- https://supp.ai/ — mesin pencari bukti ilmiah interaksi suplemen–obat berbasis literatur biomedis Ai2 (terpisah dari pencarian paper umum).
