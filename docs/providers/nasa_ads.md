# NASA ADS / SciX (Science Explorer) — Official API Reference

> **PERHATIAN:** Jangan tertukar dengan `https://api.nasa.gov/` (portal NASA Open APIs untuk APOD, Asteroid, citra satelit). **SciX / NASA ADS** adalah portal literatur ilmiah (astrofisika, fisika, sains bumi, sains umum) yang dikelola oleh Harvard-Smithsonian.

- **Primary Base URL (SciX, Direkomendasikan):** `https://api.scixplorer.org/v1/search/query`
- **Legacy Mirror (NASA ADS):** `https://api.adsabs.harvard.edu/v1/search/query` *(dapat dipilih via `NASA_ADS_BASE_URL=adsabs` jika diperlukan)*
- **SciX API Guide:** https://scixplorer.org/scixhelp/api-scix/
- **SciX Rate Limits:** https://scixplorer.org/scixhelp/policies-scix/rate-limits
- **Generate API Token:** https://scixplorer.org/user/settings/token (atau https://ui.adsabs.harvard.edu/user/settings/token)
- **Developer Docs:** https://github.com/adsabs/adsabs-dev-api/blob/master/README.md

## Authentication & Rate Limits
- Header: `Authorization: Bearer <NASA_ADS_API_KEY>`
- Env variable di Sitaka:
  - `NASA_ADS_API_KEY` — token gratis dari SciX / ADS.
  - `NASA_ADS_BASE_URL` *(opsional)* — default `https://api.scixplorer.org/v1/search/query` (`scixplorer` atau `adsabs` atau URL lengkap).
- Kuota default Search API: **5.000 request/hari** (dicek lewat header `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`).
