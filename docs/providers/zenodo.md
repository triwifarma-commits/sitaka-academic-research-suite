# Zenodo — Official API Reference

- **Base URL:** `https://zenodo.org/api/records`
- **Create Personal Access Token (Direct):** https://zenodo.org/account/settings/applications/tokens/new/
- **REST API Docs:** https://developers.zenodo.org/#rest-api
- **OpenCollection Spec:** https://artifacts.apis.io/zenodo/collections/zenodo-access-api.opencollection.json
- **Sandbox:** https://sandbox.zenodo.org

## Authentication & Rate Limits
- Pencarian publik (`GET /api/records`) **bisa jalan tanpa token** (maksimal `size=25`, 60 req/menit, 2000 req/jam).
- Dengan **Personal Access Token** (`ZENODO_ACCESS_TOKEN`):
  - Dikirim via header `Authorization: Bearer <ACCESS_TOKEN>`.
  - Maksimal `size=100` per halaman, limit naik ke 100 req/menit (5000 req/jam).
  - Search REST API endpoint: 30 req/menit.
- **Wajib/Sangat Disarankan `User-Agent` khusus** (contoh: `SitakaResearch/1.0`) agar tidak diblokir sebagai generic client.

## Cara Ambil Token
1. Login/daftar di https://zenodo.org/login/?next=%2Faccount%2Fsettings%2Fapplications%2Ftokens%2Fnew%2F
2. Isi nama token (mis. `sitaka-research`).
3. Untuk pencarian saja, scope default sudah cukup (scope `deposit:write` & `deposit:actions` hanya untuk upload/publish).
4. Salin token ke `ZENODO_ACCESS_TOKEN` di `.env`.
