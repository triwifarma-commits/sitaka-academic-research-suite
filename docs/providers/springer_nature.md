# Springer Nature — Official API Reference

- **Developer Portal & Free Meta API Key:** https://dev.springernature.com/
- **Introduction & Docs:** https://dev.springernature.com/docs/introduction/
- **Metadata API (Default & Free Tier di Sitaka):** https://dev.springernature.com/products/meta-data/
  - Endpoint: `GET https://api.springernature.com/meta/v2/json?q=...&p=10&api_key=<SPRINGER_API_KEY>`
- **Open Access API (Entitlement / Lisensi Khusus):** https://dev.springernature.com/products/open-access/
  - Endpoint: `GET https://api.springernature.com/openaccess/json?q=...&p=10&api_key=<SPRINGER_API_KEY>`
  - **Penting:** Endpoint `/openaccess/json` **tidak terbuka pada API Key Free Meta standar** (akan ditolak jika akun belum memiliki entitlement OA/TDM khusus). Karena itu, Sitaka menjaga `SPRINGER_API_MODE=meta` sebagai default dan tidak menawarkannya sebagai opsi gratis di wizard.
- **Produk Khusus / Berlisensi Lainnya:**
  - TDM (Text & Data Mining): https://dev.springernature.com/products/tdm/
  - LifeScience Meta API: https://dev.springernature.com/products/lifescience-meta-api/
  - Pharma API Bundle: https://dev.springernature.com/products/pharma-api-bundle/

## Authentication
- Query parameter: `api_key=<SPRINGER_API_KEY>`
- Env variable di Sitaka: `SPRINGER_API_KEY` (Free Tier tersedia untuk Metadata API v2).
