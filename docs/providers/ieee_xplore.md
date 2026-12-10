# IEEE Xplore — Official API Reference

- **Developer Portal & Register API Key:** https://developer.ieee.org/ (Register → *My Apps* → buat API Key)
- **Syarat Registrasi:** **Wajib memakai email institusi / universitas / perusahaan** (email pribadi seperti Gmail/Yahoo ditolak pada proses pengajuan key).
- **Chargeable Full-Text Requests Info:** https://developer.ieee.org/Chargeable_Full_Text_Requests
- **Metadata Search Endpoint (Digunakan di Sitaka):**
  `GET https://ieeexploreapi.ieee.org/api/v1/search/articles?querytext=...&max_records=10&apikey=<IEEE_API_KEY>`

## Authentication & Batasan
- Query parameter: `apikey=<IEEE_API_KEY>`
- Env variable di Sitaka: `IEEE_API_KEY`
- Pencarian metadata artikel (judul, penulis, DOI, abstrak, tahun, jumlah sitasi) termasuk dalam kuota API standar.
- Pengambilan full-text berbayar (*Chargeable Full Text Requests*) tunduk pada kuota/lisensi terpisah — Sitaka hanya memanggil endpoint metadata secara default agar aman dari biaya tak terduga.
