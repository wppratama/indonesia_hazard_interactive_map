# Requirements: WebGIS Berita Indonesia

## Ringkasan

Platform jurnalisme data geospasial **multi-bencana** yang menerbitkan artikel berita
tentang kejadian aktual di Indonesia: karhutla, gempa, banjir, erupsi, longsor, dan
kualitas udara. Setiap artikel terdiri dari tiga lapisan yang tidak boleh dipisahkan:

1. **Visualisasi** peta interaktif yang bisa dipahami pembaca umum.
2. **Provenance** yaitu rantai asal data yang dapat diperiksa, termasuk keterbatasannya.
3. **Notebook** analisis yang dapat dijalankan ulang oleh orang lain.

Misi utamanya bukan menjadi yang tercepat memberitakan, tapi menjadi rujukan yang paling
dapat diverifikasi, sekaligus mengedukasi pembaca cara membaca dan menilai data spasial.

## Posisi Editorial

Platform ini adalah **penjelas dan verifikator data**, bukan produsen prediksi cuaca atau
prediksi bencana. Ketika sebuah klaim membutuhkan model numerik, platform memakai output
model dari lembaga yang sudah kredibel (ECMWF/CAMS, NOAA, BMKG) dan berperan menjelaskan
cara membacanya. Platform tidak menerbitkan output model dispersi buatan sendiri sebagai
klaim faktual.

Konsekuensinya, kanal utamanya adalah *explanatory journalism* dengan jeda jam sampai hari
setelah kejadian, bukan *breaking news*.

## Batasan Global

- **Biaya operasional harus nol rupiah.** Semua komponen wajib berjalan di dalam batas
  gratis permanen, bukan trial berbatas waktu dan bukan kredit promosi.
- **Perangkat lunak wajib open source.** Layanan hosting pihak ketiga boleh proprietary
  selama gratis, tetapi tidak boleh menimbulkan vendor lock-in yang membuat migrasi mahal.
- **Dijalankan oleh satu orang.** Setiap keputusan desain harus mempertimbangkan beban
  perawatan jangka panjang, bukan hanya biaya awal.

---

## Requirement 1: Penerbitan Artikel Berbasis Peta

**User story:** Sebagai pembaca umum, saya ingin memahami sebuah kejadian lewat peta yang
bisa saya jelajahi, supaya saya menangkap skala dan lokasinya tanpa harus mengerti GIS.

### Acceptance Criteria

1. WHEN pembaca membuka halaman artikel THEN sistem SHALL menampilkan peta interaktif
   dengan layer data kejadian di atas basemap, beserta legenda dan skala waktu jika data
   punya dimensi waktu.
2. WHEN artikel memiliki data deret waktu THEN sistem SHALL menyediakan kontrol pemutar
   waktu (play, pause, geser) untuk menelusuri tiap langkah waktu.
3. WHEN pembaca mengarahkan kursor atau menyentuh sebuah fitur pada peta THEN sistem SHALL
   menampilkan nilai atribut fitur tersebut dalam satuan yang disertai keterangan.
4. WHEN artikel dibuka pada perangkat seluler dengan lebar viewport di bawah 640 px THEN
   sistem SHALL tetap menampilkan peta dan narasi secara terbaca tanpa scroll horizontal.
5. WHEN pembaca membuka daftar artikel THEN sistem SHALL menampilkan artikel terurut
   berdasarkan tanggal kejadian, dengan filter berdasarkan jenis kejadian dan wilayah.
6. IF JavaScript gagal dimuat atau peta gagal dirender THEN sistem SHALL tetap menampilkan
   narasi teks dan gambar statis hasil analisis sebagai fallback.

---

## Requirement 2: Provenance Data yang Wajib dan Machine-Readable

**User story:** Sebagai pembaca kritis, jurnalis lain, atau peneliti, saya ingin tahu dari
mana persisnya angka di peta ini berasal, supaya saya bisa menilai atau membantahnya.

### Acceptance Criteria

1. WHEN sebuah artikel diterbitkan THEN sistem SHALL menyertakan berkas provenance
   terstruktur yang memuat, untuk setiap sumber data: nama sumber, lembaga penerbit, URL
   atau endpoint, lisensi, waktu pengambilan data, resolusi spasial, resolusi temporal,
   dan latensi data.
2. WHEN provenance dibuat THEN sistem SHALL menghasilkannya secara otomatis dari kode
   analisis, bukan dari penulisan manual, sehingga isinya tidak dapat menyimpang dari data
   yang sebenarnya dipakai.
3. WHEN sebuah artikel diterbitkan THEN provenance SHALL memuat daftar keterbatasan data
   yang eksplisit dan tidak boleh kosong.
4. WHEN pembaca membuka artikel THEN sistem SHALL menampilkan blok provenance yang dapat
   dibaca manusia pada halaman artikel itu sendiri, bukan hanya sebagai tautan unduhan.
5. WHEN provenance dibuat THEN sistem SHALL mencatat commit hash repositori dan versi
   lingkungan komputasi yang menghasilkan artefak tersebut.
6. IF sebuah artefak data tidak memiliki provenance yang lengkap THEN proses build SHALL
   gagal dan artikel SHALL tidak diterbitkan.

---

## Requirement 3: Reproducibility

**User story:** Sebagai pembaca yang skeptis atau mahasiswa yang belajar, saya ingin
menjalankan sendiri analisis di balik artikel ini, supaya saya bisa memverifikasi hasilnya
dan belajar metodenya.

### Acceptance Criteria

1. WHEN sebuah artikel diterbitkan THEN sistem SHALL menyertakan tautan ke notebook
   analisis yang menghasilkan seluruh angka dan layer dalam artikel tersebut.
2. WHEN pengguna membuka notebook THEN sistem SHALL menyediakan definisi lingkungan yang
   dapat dipasang ulang dengan versi dependensi yang terkunci.
3. WHEN notebook dijalankan ulang atas rentang tanggal yang sama THEN notebook SHALL
   menghasilkan artefak yang setara secara numerik, dengan toleransi yang didokumentasikan
   untuk sumber data near-real-time yang isinya dapat direvisi oleh penyedia.
4. IF sebuah sumber data memerlukan kredensial THEN notebook SHALL membacanya dari
   variabel lingkungan dan SHALL mendokumentasikan cara mendapatkan kredensial gratis
   tersebut, tanpa pernah menyimpan nilainya di dalam repositori.
5. WHEN notebook gagal karena sumber data tidak tersedia THEN notebook SHALL berhenti
   dengan pesan yang menyebutkan sumber mana yang gagal, bukan menghasilkan artefak
   sebagian.

---

## Requirement 4: Edukasi Literasi Data

**User story:** Sebagai pembaca, saya ingin belajar cara menilai kredibilitas data spasial,
supaya saya tidak mudah tertipu peta yang menyesatkan di media sosial.

### Acceptance Criteria

1. WHEN sebuah artikel memakai indikator yang sering disalahpahami THEN artikel SHALL
   memuat penjelasan singkat tentang apa yang indikator itu ukur dan apa yang bukan.
2. WHEN artikel menampilkan titik panas kebakaran THEN artikel SHALL menyatakan secara
   eksplisit bahwa titik panas adalah deteksi anomali termal dan bukan konfirmasi
   kebakaran hutan, serta bahwa jumlah titik panas tidak sebanding dengan luas area
   terbakar.
3. WHEN sistem menampilkan hasil yang berasal dari model numerik THEN sistem SHALL
   membedakan secara visual antara data hasil observasi dan data hasil model.
4. WHEN sistem menampilkan data hasil model THEN sistem SHALL menyebutkan nama model,
   lembaga pembuatnya, resolusi, dan waktu inisialisasi model.
5. WHEN platform berkembang THEN sistem SHALL menyediakan halaman panduan metode yang
   dapat dirujuk lintas artikel, sehingga penjelasan konsep tidak diulang dari nol di
   setiap artikel.

---

## Requirement 5: Ketersediaan 24 Jam

**User story:** Sebagai pembaca, saya ingin situs ini bisa dibuka kapan saja, termasuk saat
trafik melonjak karena kejadian besar.

### Acceptance Criteria

1. WHEN pembaca mengakses situs pada waktu kapan pun THEN sistem SHALL menyajikan halaman
   tanpa memerlukan proses server yang harus dibangunkan lebih dulu.
2. WHEN terjadi lonjakan trafik THEN sistem SHALL tetap menyajikan konten tanpa perubahan
   konfigurasi dan tanpa menimbulkan biaya.
3. WHEN pipeline pengambilan data gagal THEN sistem SHALL tetap menyajikan artefak terakhir
   yang berhasil dibuat, dan SHALL menandai umur data tersebut kepada pembaca.
4. WHEN pipeline terjadwal gagal atau dinonaktifkan oleh platform CI THEN sistem SHALL
   memberi notifikasi kepada pemelihara.
5. WHEN sebuah halaman monitor status dibuka THEN sistem SHALL menampilkan waktu
   keberhasilan terakhir setiap pipeline.

---

## Requirement 6: Pipeline Data Otomatis

**User story:** Sebagai pemelihara tunggal, saya ingin data diperbarui otomatis, supaya
saya bisa fokus menulis analisis dan bukan menyalin berkas.

### Acceptance Criteria

1. WHEN jadwal pipeline tiba THEN sistem SHALL mengambil data terbaru dari sumber yang
   terdaftar, menghasilkan artefak, dan menerbitkannya tanpa campur tangan manusia.
2. WHEN sebuah sumber data tidak dapat dihubungi THEN pipeline SHALL mencoba ulang dengan
   jeda bertambah, dan SHALL gagal secara bersih tanpa menimpa artefak yang masih valid.
3. WHEN artefak baru dihasilkan THEN pipeline SHALL memvalidasi skemanya sebelum
   menerbitkan.
4. WHEN pipeline berhasil THEN sistem SHALL mencatat waktu jalan, sumber yang dipakai, dan
   ukuran artefak ke dalam log yang dapat diaudit.
5. IF hasil validasi menunjukkan anomali di luar batas yang wajar THEN pipeline SHALL
   menahan penerbitan dan meminta peninjauan manusia.

---

## Requirement 7: Arsip Imutabel

**User story:** Sebagai pembaca yang membuka artikel lama, saya ingin melihat data
sebagaimana adanya saat artikel itu ditulis, supaya artikel tetap dapat diperiksa.

### Acceptance Criteria

1. WHEN sebuah artikel sudah diterbitkan THEN artefak datanya SHALL tidak ditimpa oleh
   pembaruan pipeline berikutnya.
2. WHEN data pada artikel yang sudah terbit perlu dikoreksi THEN sistem SHALL menerbitkan
   versi baru dan SHALL mencatat koreksi tersebut secara terlihat pada halaman artikel,
   tanpa menghapus jejak versi sebelumnya.
3. WHEN artefak disimpan THEN sistem SHALL memberi penamaan yang memuat identitas artikel
   dan versi, sehingga tautan lama tidak berubah maknanya.

---

## Requirement 8: Kepatuhan Lisensi dan Etika Data

**User story:** Sebagai pemilik platform yang berjualan kredibilitas, saya ingin memastikan
tidak ada satu pun data atau perangkat lunak yang dipakai secara melanggar.

### Acceptance Criteria

1. WHEN sebuah sumber data ditambahkan ke registri THEN sistem SHALL mencatat lisensinya
   dan kalimat atribusi yang diwajibkan.
2. WHEN artikel menampilkan data yang mewajibkan atribusi THEN sistem SHALL menampilkan
   atribusi tersebut pada peta atau halaman artikel.
3. WHEN sistem mengambil data lewat scraping THEN sistem SHALL dibatasi pada portal data
   terbuka pemerintah atau sumber yang izinnya eksplisit, SHALL menghormati robots.txt,
   dan SHALL membatasi laju permintaan.
4. WHEN sistem memproses data THEN sistem SHALL tidak mengumpulkan atau menerbitkan data
   pribadi yang dapat mengidentifikasi individu.
5. IF sebuah komponen perangkat lunak berlisensi copyleft THEN sistem SHALL
   mendokumentasikan konsekuensi lisensinya sebelum komponen tersebut dipakai.
6. WHEN sistem menerbitkan analisis yang menyebut entitas tertentu, misalnya perusahaan
   pemegang konsesi THEN sistem SHALL memisahkan secara jelas antara fakta terukur dan
   inferensi, dan SHALL tidak menyatakan inferensi sebagai temuan pelanggaran hukum.

---

## Requirement 9: Performa dan Aksesibilitas

**User story:** Sebagai pembaca di Indonesia dengan koneksi seluler yang tidak selalu
stabil, saya ingin halaman terbuka cepat dan tetap bisa saya pakai.

### Acceptance Criteria

1. WHEN halaman artikel dimuat pada koneksi seluler lambat THEN sistem SHALL menampilkan
   narasi dan gambar pratinjau lebih dulu, dan SHALL memuat data peta secara lazy.
2. WHEN artefak data melebihi ambang ukuran yang ditetapkan THEN pipeline SHALL
   menyederhanakan geometri atau memakai format berjenjang, dan SHALL mencatat bahwa
   penyederhanaan dilakukan.
3. WHEN informasi disampaikan dengan warna THEN sistem SHALL memakai palet yang aman untuk
   defisiensi penglihatan warna dan SHALL tidak memakai warna sebagai satu-satunya pembawa
   makna.
4. WHEN pengguna menavigasi dengan papan tuts THEN seluruh kontrol peta SHALL dapat
   dijangkau dan dioperasikan.
5. WHEN sebuah visualisasi ditampilkan THEN sistem SHALL menyediakan padanan teks atau
   tabel ringkas yang menyampaikan temuan utamanya.

---

## Requirement 10: Arsitektur Multi-Bencana

**User story:** Sebagai pemelihara, saya ingin menambahkan jenis bencana baru tanpa
menyentuh lapis sajian, supaya biaya menambah vertikal kedua dan ketiga jauh lebih murah
daripada yang pertama.

### Acceptance Criteria

1. WHEN jenis bencana baru ditambahkan THEN sistem SHALL tidak memerlukan perubahan pada
   komponen peta, komponen provenance, maupun validator skema.
2. WHEN jenis bencana didefinisikan THEN sistem SHALL membacanya dari profil bencana
   terversi yang memuat ambang kesegaran data, mode pemicu pipeline, keterbatasan baku, dan
   sumber data yang relevan.
3. WHEN kontrak artefak dirancang THEN kontrak SHALL mendukung geometri titik, garis, dan
   poligon, serta raster deret waktu, sehingga tidak ada jenis bencana yang memerlukan
   format baru.
4. WHEN sebuah bencana bersifat pemantauan berkelanjutan, misalnya karhutla THEN pipeline
   SHALL berjalan menurut jadwal.
5. WHEN sebuah bencana bersifat kejadian tunggal, misalnya gempa THEN pipeline SHALL dapat
   dipicu berdasarkan identitas kejadian, dan SHALL tidak bergantung pada jadwal tetap.
6. WHEN sistem memantau kemunculan kejadian tunggal THEN sistem SHALL memberi tahu
   pemelihara ketika ada kejadian yang melewati ambang signifikansi, dan SHALL tidak
   menerbitkan artikel secara otomatis tanpa penulisan narasi oleh manusia.

---

## Requirement 11: Pemakaian Kode dan Metode Pihak Ketiga

**User story:** Sebagai pemelihara, saya ingin memanfaatkan metode yang sudah dikembangkan
peneliti lain, tanpa melanggar lisensi dan tanpa mengklaim karya orang sebagai milik
sendiri.

### Acceptance Criteria

1. WHEN kode dari repositori pihak ketiga akan dipakai THEN sistem SHALL mencatat pemilik,
   URL, commit atau versi yang dipakai, dan lisensinya sebelum kode itu diintegrasikan.
2. IF sebuah repositori tidak memuat berkas lisensi THEN sistem SHALL memperlakukan kodenya
   sebagai tidak boleh disalin atau didistribusikan, meskipun berkas metadata di dalamnya
   menyebut sebuah nama lisensi, DAN sistem SHALL meminta klarifikasi kepada pemiliknya
   sebelum dipakai.
3. WHEN metode pihak ketiga dipakai THEN artikel SHALL menyebut penulis dan sumber
   metodenya secara terlihat, bukan hanya di dalam kode.
4. WHEN artefak dihasilkan dengan bantuan kode pihak ketiga THEN provenance SHALL memuat
   entri tersendiri untuk kode itu, terpisah dari entri sumber data.
5. WHEN sistem menampilkan keluaran model THEN sistem SHALL membedakan antara model
   operasional lembaga resmi dan model akademik hasil reproduksi, karena bobot
   kredibilitas keduanya berbeda.
6. WHEN model akademik direproduksi THEN artikel SHALL menyatakan bahwa hasilnya adalah
   reproduksi metode yang dipublikasikan, bukan peringatan resmi, dan SHALL menyebut
   lembaga mana yang berwenang mengeluarkan peringatan resmi untuk bencana tersebut.

---

## Di Luar Cakupan Versi Pertama

Ditunda secara sadar, agar versi pertama dapat diselesaikan:

- CMS dan editor visual. Artikel ditulis sebagai berkas dalam repositori.
- Akun pengguna, komentar, langganan.
- Model dispersi atmosfer yang dijalankan sendiri.
- Data realtime dengan latensi di bawah satu jam.
- Dukungan multibahasa. Bahasa Indonesia lebih dulu.

Yang **tidak** ditunda adalah kemampuan multi-bencana itu sendiri. Arsitekturnya wajib
agnostik terhadap jenis bencana sejak versi pertama, karena menambahkan abstraksi itu
setelah dua vertikal berjalan jauh lebih mahal daripada menyiapkannya di awal. Yang
dibatasi hanya jumlah bencana yang **diimplementasikan** lebih dulu: karhutla, lalu gempa.
