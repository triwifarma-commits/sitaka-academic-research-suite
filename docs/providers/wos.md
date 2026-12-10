# Web of Science (Clarivate) & InCites — Official API Reference

> **PERHATIAN:** Akses Web of Science API Expanded & InCites **mewajibkan lisensi berbayar / kontrak institusi Clarivate** (tidak tersedia free tier umum).

## 1. Web of Science API Expanded (Provider `#21` di Sitaka)
- **Developer Portal & Docs:** https://developer.clarivate.com/apis/wos
- **Swagger / OpenAPI Spec:** https://developer.clarivate.com/apis/wos/swagger
- **Endpoint Utama:** `GET https://api.clarivate.com/api/wos`
- **Auth Header:** `X-ApiKey: <WOS_API_KEY>`
- **Query Params:** `databaseId=WOK`, `usrQuery=TS=(...)`, `count=5`, `firstRecord=1`
- **Paket Lisensi Clarivate:**
  - *Standard:* Basic (2 req/s, 50k/yr), Intermediate (250k/yr), Advanced (1M/yr), Premium (5 req/s, 3M/yr).
  - *Essentials:* Essentials 1 (30k/day), Essentials 2 (10k/day), Essentials 3 (5k/day).

## 2. InCites Document Level Metrics API (Companion API)
- **Developer Portal:** https://developer.clarivate.com/apis/incites
- **Fungsi:** Indikator benchmarking & metrik sitasi tingkat artikel berbasis Web of Science Core Collection.
- **Paket:** *Standard InCites Subscription* (2.000 request/hari, 2 request/detik).
- **Keterkaitan:** Gunakan `UID` / `DOI` dari hasil pencarian Web of Science API Expanded untuk analisis metrik InCites.
