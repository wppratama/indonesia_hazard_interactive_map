# Implementation Plan: WebGIS Berita Indonesia

Urutan tugas mengikuti satu prinsip: **selesaikan satu irisan vertikal lebih dulu.** Tugas 1
sampai 4 menghasilkan satu artikel yang benar-benar terbit dan dapat diverifikasi orang
lain. Setelah itu terbukti, sisanya adalah pekerjaan yang dapat diprediksi.

Kontrak artefak dibangun paling awal karena semua komponen lain bergantung padanya. Menunda
kontrak berarti menulis ulang lapis analisis dan lapis sajian dua kali.

---

## Fase 1: Kontrak dan Fondasi

- [x] 1. Menyiapkan fondasi repositori dan registri sumber data
- [x] 1.1 Buat struktur direktori dan definisi lingkungan
  - Susun direktori sesuai desain: `src/newsgis/`, `notebooks/`, `articles/`, `schemas/`, `web/`, `public/data/`
  - Tulis `environment.yml` berisi python, jupyter, papermill, geopandas, xarray, rioxarray, cdsapi, jsonschema, pyyaml
  - Hasilkan `environment.lock.yml` dengan versi terkunci
  - Tulis `.gitignore` yang mengecualikan kredensial, cache data mentah, dan keluaran sementara
  - _Requirements: 3.2_

- [x] 1.2 Buat registri sumber data
  - Tulis `data_sources.yml` memuat entri untuk setiap sumber pada tabel registri di desain
  - Setiap entri wajib punya: `ref`, `name`, `institution`, `license`, `attribution`, `spatial_resolution`, `temporal_resolution`, `latency`
  - Tandai sumber yang lisensinya belum terkonfirmasi dengan `license_status: unconfirmed`
  - Implementasikan `src/newsgis/sources/registry.py` untuk memuat dan memvalidasi registri
  - Buat pemuat registri menolak sumber `unconfirmed` saat dipakai dalam mode terbit
  - _Requirements: 8.1, 8.5_

- [x] 1.3 Buat registri profil bencana
  - Tulis `hazard_profiles.yml` dengan entri `karhutla` dan `gempa` sesuai desain
  - Setiap profil memuat `trigger`, ambang kesegaran, daftar `sources`, `authoritative_source`, dan `default_limitations`
  - Implementasikan `src/newsgis/hazards.py` untuk memuat profil dan menyuntikkan `default_limitations` ke setiap artikel bencana bersangkutan secara otomatis
  - Validasi bahwa setiap `sources` pada profil benar-benar ada di registri sumber data
  - _Requirements: 10.1, 10.2, 4.2_

- [x] 2. Membangun kontrak artefak dan penegaknya
- [x] 2.1 Tulis JSON Schema untuk `dataset.json`
  - Buat `schemas/dataset.schema.json` sesuai skema pada desain
  - Wajibkan `article`, `layers`, `provenance` beserta seluruh subfield wajibnya
  - Batasi `evidence_type` pada `observation`, `model`, `derived`
  - Dukung `kind` bernilai `point`, `line`, `polygon`, dan `raster_frames` sejak awal, supaya tidak ada bencana yang memerlukan format baru
  - Terapkan aturan kondisional: jika `evidence_type` bernilai `model` maka blok `model` wajib ada, lengkap dengan `tier`
  - Terapkan aturan kondisional: jika `model.tier` bernilai `academic_reproduction` maka `provenance.code_references` dan `authoritative_source` wajib ada
  - Definisikan `provenance.code_references` sebagai koleksi terpisah dari `provenance.sources`
  - Wajibkan `provenance.limitations` berupa array dengan minimal satu elemen
  - _Requirements: 2.1, 2.3, 4.4, 10.3, 11.4, 11.5_

- [x] 2.2 Implementasikan perakit provenance
  - Buat `src/newsgis/provenance.py` dengan kelas `ProvenanceBuilder`
  - Sediakan metode `record_source()` yang menarik metadata statis dari registri dan menggabungkannya dengan metadata runtime seperti `retrieved_at` dan `record_count`
  - Tangkap commit hash lewat `git rev-parse HEAD`, nama notebook, dan URL run CI dari variabel lingkungan
  - Sediakan metode `add_limitation()` dan kumpulan keterbatasan baku per jenis sumber, sehingga peringatan standar tentang titik panas tidak perlu ditulis ulang tiap artikel
  - _Requirements: 2.1, 2.2, 2.5_

- [x] 2.3 Implementasikan penulis artefak
  - Buat `src/newsgis/artifacts.py` dengan fungsi `write_dataset()`
  - Tulis secara atomik: rakit seluruh berkas di direktori sementara, validasi, baru pindahkan ke lokasi akhir
  - Terapkan penamaan berversi `public/data/<slug>/v<n>/` dan tolak penulisan ke versi yang sudah ada
  - Implementasikan penyederhanaan geometri otomatis bila GeoJSON melewati ambang ukuran, dan catat fakta penyederhanaan itu ke dalam `limitations`
  - _Requirements: 6.3, 7.1, 7.3, 9.2_

- [x] 2.4 Implementasikan validator sebagai gerbang build
  - Buat `src/newsgis/validate.py` yang memvalidasi `dataset.json` terhadap skema
  - Tambahkan pemeriksaan integritas referensial: setiap `source_ref` pada layer harus ada di `provenance.sources`
  - Tambahkan pemeriksaan keberadaan berkas: setiap `file` dan `frames[].file` harus benar-benar ada
  - Sediakan antarmuka CLI `python -m newsgis.validate <path>` dengan kode keluar bukan nol saat gagal
  - Tulis pengujian unit untuk validator, mencakup kasus keterbatasan kosong, layer model tanpa blok model, dan `source_ref` menggantung
  - _Requirements: 2.6, 6.3_

---

## Fase 2: Irisan Vertikal Pertama

- [ ] 3. Membangun pipeline karhutla dari sumber sampai artefak
- [x] 3.1 Implementasikan klien NASA FIRMS
  - Buat `src/newsgis/sources/firms.py` yang mengambil titik panas VIIRS untuk bbox dan rentang tanggal
  - Baca `FIRMS_MAP_KEY` dari variabel lingkungan dan berhenti dengan pesan jelas bila tidak ada
  - Dokumentasikan cara memperoleh MAP_KEY gratis di docstring modul dan README
  - Terapkan percobaan ulang dengan jeda bertambah untuk kegagalan sementara
  - Kembalikan GeoDataFrame beserta metadata pengambilan untuk perakit provenance
  - _Requirements: 3.4, 6.2_

- [x] 3.2 Buat template notebook dan notebook karhutla pertama
  - Tulis `notebooks/00_template.ipynb` berisi urutan wajib: parameter, pengambilan data, analisis, perakitan provenance, penulisan artefak, validasi
  - Tandai sel parameter agar dapat dieksekusi papermill
  - Tulis `notebooks/01_karhutla_kalbar.ipynb` yang mengambil titik panas Kalimantan Barat, mengelompokkannya secara spasial, dan menghasilkan `hotspot.geojson` dan `aoi.geojson`
  - Pastikan notebook gagal keras tanpa menghasilkan artefak sebagian bila sumber tidak tersedia
  - _Requirements: 3.1, 3.5_

- [ ] 3.3 Hasilkan artefak terbit pertama dan verifikasi kontraknya
  - Jalankan notebook, hasilkan `public/data/karhutla-kalbar-<periode>/v1/`
  - Jalankan validator dan pastikan lolos
  - Periksa manual bahwa `limitations` memuat peringatan bahwa titik panas bukan konfirmasi kebakaran dan tidak sebanding dengan luas terbakar
  - _Requirements: 2.3, 4.2_

- [ ] 4. Membangun lapis sajian minimal
- [x] 4.1 Siapkan situs Astro dan pemuat artefak
  - Inisialisasi proyek Astro di `web/`
  - Implementasikan pemuatan `dataset.json` pada waktu build untuk menghasilkan rute artikel statis
  - Buat base URL artefak dapat dikonfigurasi lewat satu variabel lingkungan, sesuai rencana pemindahan ke R2
  - _Requirements: 1.1_

- [x] 4.2 Implementasikan komponen peta yang agnostik jenis bencana
  - Buat komponen `MapView` berbasis MapLibre GL JS
  - Render layer berdasarkan `kind`, bukan berdasarkan jenis bencana: `point`, `line`, dan `polygon` sekaligus, agar vertikal gempa tidak memerlukan komponen baru
  - Implementasikan pewarnaan koroplet untuk `polygon` menurut `style.field`
  - Implementasikan popup yang menampilkan atribut fitur beserta satuannya
  - Terapkan pemuatan lazy untuk data peta, sehingga narasi tampil lebih dulu
  - _Requirements: 1.1, 1.3, 9.1, 10.1_

- [x] 4.3 Implementasikan blok provenance dan penanda kesegaran
  - Buat komponen `ProvenanceBlock` yang merender tabel sumber dan daftar keterbatasan dalam bahasa yang mudah dibaca
  - Tampilkan tautan ke notebook, commit, dan run CI
  - Hitung umur data dari `retrieved_at` dan tampilkan peringatan visual bila melewati `freshness_threshold_hours`
  - Render atribusi wajib setiap sumber pada peta atau kaki halaman
  - _Requirements: 2.4, 5.3, 8.2_

- [x] 4.4 Implementasikan pembeda visual observasi dan model
  - Render layer `evidence_type: "model"` dengan perlakuan visual berbeda dan label MODEL pada legenda
  - Tampilkan metadata model, yaitu nama, lembaga, resolusi, dan waktu inisialisasi, pada legenda layer bersangkutan
  - Bedakan tampilan `tier` bernilai `institutional_operational` dan `academic_reproduction`, dan untuk yang kedua tampilkan penafian bahwa hasilnya bukan peringatan resmi beserta nama lembaga yang berwenang
  - Render blok atribusi kode pihak ketiga dari `provenance.code_references`
  - Render `reader_note` setiap layer di dekat kontrol legendanya
  - _Requirements: 4.1, 4.3, 4.4, 11.3, 11.5, 11.6_

- [ ] 4.5 Terbitkan artikel pertama dan tutup irisan vertikal
  - Tulis narasi artikel di `articles/` dalam Markdown
  - Hasilkan gambar statis dari notebook sebagai fallback bila peta gagal dirender
  - Rangkai halaman artikel dari narasi, peta, blok provenance, dan tautan notebook
  - Verifikasi bahwa orang lain dapat menjalankan notebook dari nol memakai lingkungan terkunci
  - _Requirements: 1.6, 3.1, 3.3_

---

## Fase 3: Lapis Observasi dan Model

- [ ] 5. Menambahkan bukti asap terobservasi
- [ ] 5.1 Implementasikan klien Sentinel-5P
  - Buat `src/newsgis/sources/s5p.py` yang mengambil UV Aerosol Index dari Copernicus Data Space
  - Dokumentasikan cara registrasi akun gratis dan baca kredensial dari variabel lingkungan
  - Petakan granul ke bbox dan rentang waktu, dan tangani celah liputan
  - _Requirements: 3.4, 4.3_

- [ ] 5.2 Implementasikan perender frame raster
  - Tambahkan fungsi di `src/newsgis/artifacts.py` untuk merender DataArray menjadi PNG dengan palet dan rentang nilai tetap
  - Hasilkan entri layer `kind: "raster_frames"` beserta `bounds` dan `value_scale`
  - Pakai palet yang aman untuk defisiensi penglihatan warna
  - Hasilkan gambar legenda yang selaras dengan `value_scale`
  - _Requirements: 4.3, 9.3_

- [ ] 6. Menambahkan field PM2.5 dari CAMS
- [ ] 6.1 Implementasikan klien CAMS
  - Buat `src/newsgis/sources/cams.py` memakai `cdsapi` terhadap Atmosphere Data Store
  - Ambil PM2.5 permukaan dan AOD untuk bbox dan rentang waktu
  - Catat waktu inisialisasi model dan resolusi ke metadata layer
  - Dokumentasikan registrasi ADS gratis dan kewajiban atribusi Copernicus
  - _Requirements: 4.4, 8.1, 8.2_

- [ ] 6.2 Implementasikan pemutar waktu
  - Buat komponen `TimeSlider` dengan kontrol play, pause, dan geser
  - Sinkronkan frame raster dengan posisi waktu dan lakukan pramuat frame berikutnya
  - Tampilkan cap waktu dalam WIB sambil menyimpan UTC sebagai nilai dasarnya
  - Pastikan seluruh kontrol dapat dioperasikan dengan papan tuts
  - _Requirements: 1.2, 9.4_

- [ ] 6.3 Sediakan nilai titik sebagai pendamping raster
  - Hasilkan GeoJSON titik berisi nilai PM2.5 pada lokasi penting, misalnya ibu kota kabupaten
  - Tampilkan angkanya pada popup, sebagai kompensasi hilangnya presisi piksel akibat pemakaian PNG
  - _Requirements: 1.3, 9.5_

---

## Fase 4: Otomasi dan Ketahanan 24 Jam

- [ ] 7. Mengotomasi pipeline
- [ ] 7.1 Buat workflow pipeline terjadwal
  - Tulis `.github/workflows/pipeline-karhutla.yml` dengan pemicu `schedule` dalam UTC dan `workflow_dispatch`
  - Jalankan notebook memakai papermill dengan parameter rentang tanggal
  - Simpan kredensial sebagai GitHub Secrets
  - Jalankan validator dan hentikan workflow bila gagal
  - Commit artefak yang berhasil ke repositori, yang sekaligus berfungsi sebagai keepalive terhadap auto-disable 60 hari
  - _Requirements: 6.1, 6.4, 5.4_

- [ ] 7.2 Implementasikan gerbang deteksi anomali
  - Tambahkan pemeriksaan kewajaran: lonjakan jumlah rekaman ekstrem, nilai di luar rentang fisis, geometri kosong
  - Bila anomali terdeteksi, tahan penerbitan dan buka issue alih-alih menerbitkan
  - _Requirements: 6.5_

- [ ] 7.3 Implementasikan pelaporan status dan pemeriksaan kesegaran
  - Hasilkan `public/data/status.json` berisi waktu keberhasilan terakhir, sumber yang dipakai, dan ukuran artefak setiap pipeline
  - Buat halaman status yang merender berkas tersebut
  - Tulis `.github/workflows/freshness-check.yml` yang berjalan mingguan, membaca `status.json`, dan membuka GitHub Issue bila ada pipeline yang basi
  - _Requirements: 5.4, 5.5, 6.4_

- [ ] 8. Menyiapkan deployment
- [ ] 8.1 Konfigurasikan build dan deploy situs statis
  - Tulis `.github/workflows/deploy.yml` yang membangun situs Astro dan menerbitkannya ke Cloudflare Pages
  - Jalankan validator seluruh artefak sebagai prasyarat deploy, sehingga artikel tanpa provenance lengkap tidak pernah terbit
  - Verifikasi jumlah berkas terhadap batas 20.000 dan gagalkan build bila mendekati ambang
  - _Requirements: 2.6, 5.1, 5.2_

- [ ] 8.2 Siapkan basemap mandiri
  - Unduh ekstrak Indonesia dari basemap Protomaps dalam format PMTiles
  - Unggah ke bucket R2 publik dan konfigurasikan CORS untuk permintaan range
  - Arahkan MapLibre ke PMTiles tersebut lewat protokol PMTiles
  - Render atribusi OpenStreetMap sesuai kewajiban ODbL
  - Dokumentasikan prosedur pembaruan basemap berkala
  - _Requirements: 8.1, 8.2_

- [ ] 8.3 Implementasikan pemindahan artefak besar ke R2
  - Tambahkan langkah pipeline yang mengunggah frame raster ke R2 alih-alih repositori
  - Pakai variabel base URL yang sudah disiapkan pada tugas 4.1 agar tidak ada perubahan kode di lapis sajian
  - Verifikasi bahwa artefak lama tetap dapat diakses setelah pemindahan
  - _Requirements: 7.1, 7.3_

---

## Fase 5: Vertikal Kedua, Gempa

Fase ini adalah uji nyata apakah abstraksi multi-bencana benar-benar berhasil. Ukuran
keberhasilannya konkret: **menambah vertikal gempa tidak boleh memerlukan perubahan pada
`MapView`, `ProvenanceBlock`, maupun validator.** Kalau ternyata perlu, abstraksinya salah
dan harus diperbaiki di lapis kontrak, bukan ditambal di lapis sajian.

- [ ] 9. Membangun pipeline gempa berbasis kejadian
- [ ] 9.1 Implementasikan klien USGS
  - Buat `src/newsgis/sources/usgs.py` untuk mengambil detail kejadian berdasarkan ID dari Earthquake API
  - Ambil grid dan kontur MMI dari produk ShakeMap, serta paparan populasi per kelas MMI dari produk PAGER
  - Catat versi ShakeMap yang dipakai ke provenance, karena produk ini direvisi berulang
  - _Requirements: 6.1, 7.2_

- [ ] 9.2 Implementasikan sumber populasi dan batas administrasi
  - Buat `src/newsgis/sources/population.py` untuk mengambil raster WorldPop bagi bbox kejadian
  - Buat `src/newsgis/sources/admin.py` untuk memuat batas administrasi tingkat kabupaten dan kecamatan
  - Klarifikasi dan catat lisensi batas administrasi sebelum dipakai dalam artikel terbit
  - _Requirements: 8.1, 8.5_

- [ ] 9.3 Implementasikan analisis paparan penduduk
  - Buat `src/newsgis/analysis/exposure.py` yang menghitung statistik zonal populasi terhadap kelas MMI per unit administratif
  - Hasilkan layer `polygon` berisi kabupaten dengan atribut jumlah penduduk per kelas MMI
  - Hasilkan layer `point` untuk episentrum dan layer `line` untuk kontur MMI
  - Bandingkan hasil sendiri dengan angka PAGER dan sertakan kedua angka pada artefak
  - _Requirements: 10.3_

- [ ] 9.4 Tulis notebook gempa dan terapkan pemisahan konsep dampak
  - Tulis `notebooks/02_gempa_ntt.ipynb` terparameter ID kejadian
  - Beri nama layer dan `reader_note` yang membedakan secara eksplisit antara intensitas guncangan, penduduk terpapar, perkiraan kerusakan, dan dampak terverifikasi
  - Sertakan parameter gempa versi BMKG sebagai rujukan utama dan versi USGS sebagai pembanding, beserta penjelasan mengapa keduanya dapat berbeda
  - Suntikkan `default_limitations` profil gempa dari `hazard_profiles.yml`
  - _Requirements: 4.1, 4.2, 4.3_

- [ ] 9.5 Implementasikan pemantau kejadian dan penganalisis terpisah
  - Tulis `.github/workflows/watch-gempa.yml` yang berjalan tiap 30 menit, memeriksa USGS terhadap `watch_threshold`, dan hanya membuka GitHub Issue tanpa menerbitkan apa pun
  - Buat pemantau menyimpan catatan kejadian yang sudah dilaporkan agar tidak membuka issue ganda
  - Tulis `.github/workflows/pipeline-gempa.yml` yang dipicu `workflow_dispatch` dengan parameter ID kejadian
  - _Requirements: 10.4, 10.5, 10.6_

- [ ] 9.6 Verifikasi abstraksi multi-bencana
  - Terbitkan artikel gempa dan konfirmasi bahwa tidak ada perubahan pada `MapView`, `ProvenanceBlock`, maupun validator
  - Catat setiap penyimpangan yang ditemukan sebagai perbaikan pada lapis kontrak
  - _Requirements: 10.1_

- [ ] 10. Mengevaluasi peatfr sebagai analisis tambahan
- [ ] 10.1 Selesaikan status lisensi lebih dulu
  - Hubungi pemilik repositori dan minta berkas `LICENSE` ditambahkan, karena `DESCRIPTION` menyebut MIT tetapi berkas lisensinya tidak ada
  - Catat entri `peatfr` di `provenance.code_references` dengan `license_status: unconfirmed`
  - Sampai status bersih, batasi pemakaian pada perujukan metode saja, tanpa penyalinan kode
  - _Requirements: 11.1, 11.2_

- [ ] 10.2 Verifikasi ketersediaan data masukan sebelum berinvestasi
  - Uji ketersediaan deret waktu tinggi muka air tanah gambut yang terbuka untuk wilayah kajian
  - Petakan curah hujan ke CHIRPS, suhu ke ERA5, dan kelembapan tanah ke SMAP atau ESA CCI
  - Jika data muka air tanah tidak tersedia, hentikan integrasi dan dokumentasikan alasannya, karena memaksakan proksi akan menghasilkan angka tanpa dasar
  - _Requirements: 3.4_

- [ ] 10.3 Integrasikan sebagai produsen artefak berbahasa R
  - Tambahkan langkah `r-lib/actions/setup-r` pada workflow, pasang paket pada commit terkunci sebagai dependensi tanpa menyalin kodenya ke repositori
  - Tulis skrip R yang menghasilkan `dataset.json` valid dan lolos validator Python yang sama, tanpa jalur khusus
  - Tandai layer hasilnya dengan `evidence_type: "model"` dan `model.tier: "academic_reproduction"`
  - _Requirements: 11.4, 11.5_

- [ ] 10.4 Tulis artikel bergenre penjelasan metode
  - Susun narasi sebagai reproduksi metode yang dipublikasikan, bukan sebagai prakiraan risiko resmi
  - Sebut penulis paket secara terlihat di halaman artikel
  - Nyatakan bahwa KLHK dan BMKG adalah pihak berwenang untuk peringatan resmi karhutla
  - Jelaskan asumsi dan batas metode, termasuk keterbatasan data masukan yang dipakai
  - _Requirements: 11.3, 11.6_

---

## Fase 6: Lapis Edukasi dan Kualitas

- [ ] 11. Membangun lapis edukasi
- [ ] 11.1 Buat halaman panduan metode
  - Tulis halaman penjelasan konsep yang dapat dirujuk lintas artikel: cara membaca titik panas, perbedaan observasi satelit dan model, arti resolusi spasial, arti latensi data
  - Tulis penjelasan khusus gempa: perbedaan magnitudo dan intensitas, dan rantai konsep guncangan lalu paparan lalu kerusakan lalu dampak terverifikasi
  - Tulis penjelasan mengapa dua lembaga kredibel dapat menghasilkan angka berbeda untuk kejadian yang sama
  - Implementasikan tautan dari `reader_note` layer ke bagian panduan yang relevan
  - _Requirements: 4.5, 4.1_

- [ ] 11.2 Buat halaman katalog sumber data
  - Render `data_sources.yml` menjadi halaman publik berisi lisensi, resolusi, latensi, dan cara mengakses setiap sumber secara gratis
  - Tujuannya agar pembaca dapat memakai sumber yang sama untuk analisisnya sendiri
  - _Requirements: 4.5, 8.1_

- [ ] 12. Menyelesaikan indeks, performa, dan aksesibilitas
- [ ] 12.1 Implementasikan indeks artikel dan penyaringan
  - Bangun halaman daftar artikel terurut menurut tanggal kejadian
  - Terapkan penyaringan menurut jenis kejadian dan wilayah, dijalankan sepenuhnya di sisi klien agar tetap statis
  - _Requirements: 1.5_

- [ ] 12.2 Terapkan tata letak responsif dan padanan teks
  - Pastikan peta dan narasi terbaca pada viewport di bawah 640 px tanpa scroll horizontal
  - Sediakan tabel ringkas temuan utama sebagai padanan teks setiap visualisasi
  - Verifikasi navigasi papan tuts pada seluruh kontrol peta
  - _Requirements: 1.4, 9.4, 9.5_

- [ ] 12.3 Implementasikan alur koreksi
  - Terapkan penerbitan versi baru artikel dengan catatan koreksi yang terlihat pada halaman
  - Pastikan versi sebelumnya tetap dapat diakses
  - _Requirements: 7.2_

- [ ] 13. Menulis dokumentasi kontributor
  - Tulis README berisi cara menyiapkan lingkungan, cara memperoleh setiap kredensial gratis, dan cara menjalankan notebook secara lokal
  - Dokumentasikan kontrak artefak agar kontributor dapat menambah jenis kejadian baru
  - Dokumentasikan aturan editorial: pemisahan fakta terukur dan inferensi, serta larangan menerbitkan model dispersi buatan sendiri sebagai klaim faktual
  - _Requirements: 3.2, 3.4, 8.6_
