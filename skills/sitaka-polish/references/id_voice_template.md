# Preset Suara Penulis: [NAMA] (Bahasa Indonesia)

Kerangka opsional untuk menyusun profil suara penulis pada `/sitaka-polish`. Salin berkas ini menjadi `voice-<nama>-id.md`, lalu isi setiap bagian berdasarkan korpus tulisan asli penulis sendiri.

**Berkas ini adalah template kosong.** Selama masih berisi penanda `[NAMA]`, `/sitaka-polish` memperlakukannya sebagai kerangka dan tidak menerapkannya saat menyunting.

Aturan format default: keluaran tidak memuat *em dash* (U+2014) maupun *en dash* (U+2013) di badan prosa, kecuali penulis memang memakainya secara konsisten dan menyatakannya pada Bagian 2.

---

## 0. Korpus dan Dasar Bukti

Daftar tulisan asli yang disusun sendiri tanpa bantuan AI sebagai patokan gaya:

| Tingkat | Dokumen | Tahun | Register | Alasan |
|---|---|---|---|---|
| A. Patokan | [judul] | [tahun] | [akademik, ajar, atau semiformal] | [penulis tunggal, tanpa AI] |
| B. Pendukung | [judul] | [tahun] | [register] | [misalnya catatan kuliah atau esai] |
| D. Tidak dipakai | [judul] | [tahun] | [register] | [misalnya banyak penulis atau suntingan AI] |

Tingkat keyakinan tiap penanda pada Bagian 2:
- **[K]** terkonfirmasi (muncul di tiga dokumen atau lebih)
- **[S]** stabil (muncul pada tulisan lama maupun baru)
- **[T]** tentatif (baru teramati pada satu dokumen)

## 1. Metrik Sasaran

Jalankan `python skills/sitaka-polish/scripts/sitaka_metrics.py tulisan.md --preset akademik` pada dokumen tingkat A dan B, lalu salin hasilnya ke sini:

| Dokumen | Rerata panjang kalimat | Simpangan baku | Konektor per 100 kata | Kepadatan pemadat |
|---|---|---|---|---|
| [judul] | [angka] | [angka] | [angka] | [angka] |

Rentang sasaran penyuntingan:

| Metrik | Min | Maks |
|---|---|---|
| Rerata panjang kalimat | [angka] | [angka] |
| Simpangan baku | [angka] | [angka] |
| Kalimat 28 kata ke atas | [persen] | [persen] |
| Konektor per 100 kata | [angka] | [angka] |
| *merupakan* per 1.000 kata | [angka] | [angka] |

Prinsip dasar: tulisan asli penulis harus lulus. Jika tulisan asli penulis berstatus `PERIKSA` pada ambang bawaan `sitaka_metrics.py`, sesuaikan rentang target di preset ini, bukan memaksa tulisan berubah.

## 2. Penanda Suara

### 2.1 [Nama kebiasaan] **[K/S/T]**
[Uraian singkat, misalnya: memakai *adalah* alih-alih *merupakan*; membuka paragraf langsung dengan data; memakai *kita* pada teks ajar.]

> [Contoh kalimat asli dari dokumen tingkat A.]

### 2.2 [Nama kebiasaan] **[K/S/T]**
[Uraian dan contoh.]

## 3. Pola yang Bukan Suara Penulis

| Absen dari korpus | Tindakan |
|---|---|
| [pola] | [penggantinya] |

## 4. Contoh Penerapan

**Sebelum:**
> [paragraf keluaran AI]

**Sesudah:**
> [paragraf yang sama dalam suara penulis]

## 5. Catatan Cakupan

[Register yang belum terwakili, dokumen yang tahunnya belum pasti, atau penanda yang masih tentatif.]
