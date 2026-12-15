# Calibration Examples (EN & ID)

Worked before-and-after examples showing how to eliminate AI-isms, calques, nominalizations, mechanical triplets, and monotone openers while keeping facts, structure, and voice intact.

## Contoh EN: Esai Umum (Full Calibration)

**Before (AI-sounding):**
> Great question! Here is an essay on this topic. I hope this helps!
>
> AI-assisted coding serves as an enduring testament to the transformative potential of large language models, marking a pivotal moment in the evolution of software development. In today's rapidly evolving technological landscape, these groundbreaking tools—nestled at the intersection of research and practice—are reshaping how engineers ideate, iterate, and deliver, underscoring their vital role in modern workflows.
>
> - 💡 **Speed:** Code generation is significantly faster, reducing friction and empowering developers.
> - 🚀 **Quality:** Output quality has been enhanced through improved training, contributing to higher standards.
>
> While specific details are limited based on available information, it could potentially be argued that these tools might have some positive effect. In conclusion, the future looks bright. Let me know if you'd like me to expand on any section!

**Final Rewrite:**
> AI coding assistants can make you faster at the boring parts. Not everything. Definitely not architecture.
>
> They're great at boilerplate: config files, test scaffolding, repetitive refactors. They're also great at sounding right while being wrong. I've accepted suggestions that compiled, passed lint, and still missed the point because I stopped paying attention.
>
> People I talk to tend to land in two camps. Some use it like autocomplete for chores and review every line. Others disable it after it keeps suggesting patterns they don't want. Both feel reasonable.
>
> The productivity metrics are slippery. GitHub can say Copilot users "accept 30% of suggestions," but acceptance isn't correctness, and correctness isn't value. If you don't have tests, you're basically guessing.

---

## Contoh ID-1: Abstrak Teknis (Nominalisasi, Triplet, Penutup Faktual)

**Sebelum:**
> Dalam era perkembangan teknologi nuklir yang semakin pesat, baterai nuklir merupakan salah satu inovasi yang memegang peranan penting. Teknologi ini melakukan pemanfaatan terhadap proses peluruhan bahan radioaktif, yang mana hal ini memberikan pengaruh terhadap dihasilkannya arus listrik searah. Berbagai keunggulan seperti efisiensi, keandalan, dan umur pakai yang panjang menjadikannya solusi yang menjanjikan untuk masa depan energi.

**Sesudah:**
> Pada baterai nuklir tidak digunakan reaksi fisi, melainkan peluruhan bahan radioaktif. Peluruhan itu melepaskan elektron yang menumbuk semikonduktor dan menghasilkan arus searah. Keunggulannya ada pada umur pakai, karena sebagian jenis bertahan sampai puluhan tahun. Efisiensinya sendiri masih rendah.

---

## Contoh ID-2: Kalke yang Lolos Metrik

**Sebelum:**
> Enam teknologi pemungkin pada Gambar 3.12 adalah eksoskeleton, teknologi aditif, jaringan 5G dan seterusnya, realitas campuran, rantai blok industri, dan pesawat nirawak. Dua di antaranya berkaitan langsung dengan ekonomi sirkular. Teknologi aditif memungkinkan komponen pengganti dicetak sesuai kebutuhan sehingga produk lama dapat diperbaiki alih-alih dibuang. Rantai blok industri memungkinkan asal-usul dan riwayat sebuah komponen ditelusuri, dan ketertelusuran itulah syarat agar sebuah komponen bekas dapat dipercaya untuk dipakai ulang atau diremanufaktur.

**Sesudah:**
> Gambar 3.12 menyajikan enam teknologi pendukung utama: eksoskeleton, manufaktur aditif, jaringan 5G dan generasi berikutnya, realitas campuran, rantai blok industri, serta pesawat nirawak. Dua di antaranya berkaitan langsung dengan prinsip ekonomi sirkular. Manufaktur aditif memfasilitasi pembuatan suku cadang pengganti sesuai kebutuhan, sehingga memperpanjang masa pakai produk lama tanpa harus membuangnya. Sementara itu, rantai blok industri merekam riwayat serta asal-usul komponen sehingga keduanya dapat ditelusuri, dan ketertelusuran itu menjadi prasyarat bagi penggunaan ulang maupun proses remanufaktur.

---

## Contoh ID-3: Personifikasi & Pembuka Monoton yang Lolos Metrik

**Sebelum:**
> Bacalah tabel itu dari atas ke bawah dan Anda akan melihat pola yang khas. Pada ambang 0,70 model sangat berhati-hati. Ia hanya menyalakan 23 alarm dan semuanya benar, sehingga presisinya sempurna. Harganya mahal, karena 45 kegagalan lolos tanpa peringatan. Pada ambang 0,10 model berubah menjadi sangat cerewet, karena ia menangkap 60 dari 68 kegagalan tetapi membayar keberanian itu dengan 87 alarm palsu.

**Sesudah:**
> Pada Tabel 5.3 dapat kita lihat kompromi antara presisi dan *recall* pada setiap ambang. Pada ambang 0,70, model bekerja sangat konservatif karena dari 23 peringatan yang dikeluarkan, semuanya adalah kegagalan aktual sehingga presisi mencapai 1,0000. Akibatnya, ada 45 kasus kegagalan yang terlewat dan *recall* hanya 0,3382. Sebaliknya, jika ambang diturunkan ke 0,10, model akan bekerja jauh lebih agresif dan berhasil menangkap 60 dari 68 kegagalan (*recall* 0,8824), tetapi juga menghasilkan 87 alarm palsu. Karena itu, presisinya turun menjadi 0,4082.
