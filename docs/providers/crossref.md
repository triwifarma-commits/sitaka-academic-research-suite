# Crossref — Official API Reference

- **Base URL:** `https://api.crossref.org/works` (atau `/v1/works`)
- **Access & Authentication Docs:** https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/
- **Metadata Plus Keys (Paid):** https://www.crossref.org/documentation/metadata-plus/metadata-plus-keys/
- **Manage Metadata Plus Keys:** https://manage.crossref.org/keys
- **Metadata Plus Snapshots:** https://www.crossref.org/documentation/metadata-plus/metadata-plus-snapshots/
- **API Versioning:** https://www.crossref.org/documentation/retrieve-metadata/api-versioning/
- **Text & Data Mining:** https://www.crossref.org/documentation/retrieve-metadata/text-and-data-mining/

## Tiers & Authentication

| Tier | Auth Method | Kapan Dipakai |
|---|---|---|
| **Public** | Tanpa auth | Uji cepat satu-dua kali |
| **Polite (Recommended, Gratis)** | `mailto` query param + `User-Agent` header | Default riset & skrip (tanpa daftar akun) |
| **Metadata Plus (Berbayar)** | Header `crossref-api-key: Bearer YOUR_API_KEY` | Aplikasi produksi butuh rate limit tinggi / snapshots |

## Env Variables di Sitaka
- `CROSSREF_EMAIL` *(Gratis, disarankan)* — dikirim via `?mailto=...` dan `User-Agent: SitakaResearch/1.0 (mailto:...)`.
- `CROSSREF_PLUS_API_KEY` *(Opsional, berbayar)* — dikirim via header `crossref-api-key: Bearer <KEY>`.

## Catatan Penting
- Crossref REST API gratis **tidak butuh API Key** — cukup isi email Anda di `CROSSREF_EMAIL`.
- Pastikan format header Metadata Plus selalu memakai prefix `Bearer ` (jika lupa `Bearer`, API mengembalikan `401`).
- Jangan tertukar dengan API Key *Similarity Check / iThenticate* atau *Legacy OpenURL `pid`*.
