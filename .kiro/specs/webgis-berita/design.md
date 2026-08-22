# Design: WebGIS Berita Indonesia

## Keputusan Arsitektur Inti

Satu keputusan menentukan hampir semua keputusan lain:

> **Notebook adalah produsen artefak. Situs web adalah konsumen artefak. Keduanya tidak
> pernah saling memanggil saat pembaca membuka halaman.**

Situs adalah berkas statis murni. Tidak ada Python yang berjalan saat pembaca datang, tidak
ada database, tidak ada API. Semua komputasi terjadi lebih awal di CI, hasilnya dibekukan
menjadi berkas, lalu disajikan lewat CDN.

Ini yang secara langsung menyelesaikan tiga syarat sekaligus:

| Syarat | Bagaimana keputusan ini menyelesaikannya |
| --- | --- |
| Aktif 24 jam | Berkas statis di CDN tidak punya proses yang bisa mati atau tidur |
| Gratis permanen | Tidak ada compute yang berjalan terus, hanya penyimpanan dan bandwidth |
| Reproducible | Artefak yang disajikan adalah keluaran notebook itu sendiri, bukan turunannya |

Jebakan yang dihindari: free tier Render, Railway, Fly, dan Streamlit Community Cloud
menidurkan aplikasi setelah idle atau membatasi jam aktif bulanan. Aplikasi Python yang
selalu hidup 24 jam **tidak** benar-benar gratis. Situs statis benar-benar gratis.

```
                 ┌─────────────────────────────────────────┐
                 │  SUMBER DATA (lembaga kredibel, gratis) │
                 │  FIRMS · Sentinel-5P · CAMS · ERA5 ·     │
                 │  BMKG · BNPB · USGS                     │
                 └────────────────────┬────────────────────┘
                                      │ dijadwalkan (cron)
                 ┌────────────────────▼────────────────────┐
                 │  LAPIS ANALISIS  (GitHub Actions)       │
                 │  notebook + papermill                   │
                 │  geopandas · xarray · rioxarray         │
                 └────────────────────┬────────────────────┘
                                      │ menulis artefak + provenance
                 ┌────────────────────▼────────────────────┐
                 │  ARTEFAK  (kontrak antar lapis)         │
                 │  dataset.json · *.geojson · *.png       │
                 │  *.pmtiles                              │
                 └──────────┬───────────────────┬──────────┘
                            │ kecil             │ besar (>20 MB)
                 ┌──────────▼─────────┐ ┌───────▼──────────┐
                 │ Cloudflare Pages   │ │ Cloudflare R2    │
                 │ (situs + artefak)  │ │ (basemap, raster)│
                 └──────────┬─────────┘ └───────┬──────────┘
                            └─────────┬─────────┘
                 ┌────────────────────▼────────────────────┐
                 │  LAPIS SAJIAN  (Astro + MapLibre)       │
                 │  statis, 24 jam, tanpa server           │
                 └─────────────────────────────────────────┘
```

---

## Strategi Ketersediaan 24 Jam

Perlu dipisahkan dua hal yang sering dicampur:

- **Penyajian** harus hidup 24 jam. Diselesaikan oleh CDN statis. Tidak ada yang perlu
  dijaga.
- **Komputasi** hanya perlu hidup beberapa menit per hari. Diselesaikan oleh CI terjadwal.

Jadi tidak ada satu pun komponen yang perlu berupa proses jangka panjang. Ini yang membuat
target 24 jam bisa dicapai dengan biaya nol dan tanpa VPS.

### Penjadwalan

GitHub Actions dengan pemicu `schedule`. Untuk repositori publik, runner standar tidak
dikenai kuota menit, sehingga syarat open source dan syarat gratis di sini saling
menguatkan, bukan saling bertentangan.

Tiga jebakan yang harus ditangani secara eksplisit di desain:

1. **Auto-disable 60 hari.** GitHub menonaktifkan workflow terjadwal pada repositori publik
   yang tidak punya aktivitas selama 60 hari berturut-turut. Karena pipeline ini justru
   dirancang berjalan tanpa campur tangan manusia, repositori bisa saja tidak menerima
   commit manual selama berbulan-bulan, dan pipeline mati diam-diam. Mitigasi: pipeline
   melakukan commit artefak ke repositori pada setiap keberhasilan, yang sekaligus
   berfungsi sebagai keepalive.
2. **Cron tidak tepat waktu.** Jadwal GitHub Actions dapat tertunda saat beban platform
   tinggi. Desain tidak boleh mengandalkan presisi waktu jalan. Semua penandaan waktu pada
   artefak memakai waktu pengambilan data yang sebenarnya, bukan waktu jadwal.
3. **Zona waktu UTC.** Ekspresi cron dievaluasi dalam UTC. Jadwal ditulis dalam UTC dan
   dikonversi ke WIB hanya pada lapis tampilan.

### Deteksi kegagalan senyap

Ini risiko terbesar dari sistem otomatis satu orang: pipeline mati dan tidak ada yang tahu
selama berminggu-minggu, sementara situs terus menampilkan data lama seolah masih segar.

Mitigasi berlapis:

- Setiap artefak memuat `retrieved_at`. Lapis sajian menghitung umur data dan menampilkan
  peringatan visual bila melewati ambang kesegaran per jenis data.
- Berkas `status.json` global memuat waktu keberhasilan terakhir setiap pipeline, disajikan
  di halaman status.
- Workflow terpisah yang berjalan mingguan membaca `status.json` dan membuka GitHub Issue
  bila ada pipeline yang basi. Issue memicu notifikasi email bawaan GitHub, jadi tidak
  perlu layanan notifikasi tambahan.

---

## Kontrak Artefak

Ini bagian terpenting dari desain. Selama kontrak ini dipatuhi, lapis analisis dan lapis
sajian dapat berkembang terpisah, dan keduanya dapat diganti tanpa merombak yang lain.

### Tata letak

```
public/data/<article-slug>/v<n>/
├── dataset.json          # manifes + provenance, satu berkas, ditulis atomik
├── hotspot.geojson       # layer titik
├── aoi.geojson           # batas wilayah kajian
└── frames/
    ├── pm25_2026-08-20T00.png
    └── pm25_2026-08-20T03.png
```

Manifes dan provenance sengaja disatukan dalam satu berkas. Alasannya bukan kerapian, tapi
konsistensi: keduanya ditulis dalam satu operasi atomik oleh notebook, sehingga mustahil
terjadi kondisi di mana daftar layer sudah diperbarui tapi provenance masih menunjuk
pengambilan data yang lama.

### Skema `dataset.json`

```jsonc
{
  "schema_version": "1.0.0",
  "article": {
    "slug": "karhutla-kalbar-2026-08",
    "version": 1,
    "title": "Sebaran Titik Panas dan Asap di Kalimantan Barat, Agustus 2026",
    "hazard": "karhutla",
    "region": { "adm1": "Kalimantan Barat", "bbox": [108.8, -3.1, 114.3, 1.7] },
    "event_period": { "start": "2026-08-15", "end": "2026-08-21" },
    "published_at": "2026-08-22T04:00:00Z"
  },

  "layers": [
    {
      "id": "hotspot",
      "title": "Titik panas VIIRS",
      "kind": "point",
      "evidence_type": "observation",       // observation | model | derived
      "file": "hotspot.geojson",
      "source_ref": "firms_viirs_nrt",
      "style": { "palette": "viridis", "field": "frp", "unit": "MW" },
      "reader_note": "Setiap titik adalah piksel 375 m yang terdeteksi lebih panas dari sekitarnya."
    },
    {
      "id": "pm25",
      "title": "Perkiraan PM2.5 permukaan",
      "kind": "raster_frames",
      "evidence_type": "model",
      "frames": [
        { "t": "2026-08-20T00:00:00Z", "file": "frames/pm25_2026-08-20T00.png" },
        { "t": "2026-08-20T03:00:00Z", "file": "frames/pm25_2026-08-20T03.png" }
      ],
      "bounds": [108.8, -3.1, 114.3, 1.7],
      "value_scale": { "min": 0, "max": 250, "unit": "ug/m3", "encoding": "linear_alpha" },
      "source_ref": "cams_global_forecast",
      "model": {
        "name": "CAMS global atmospheric composition forecast",
        "institution": "ECMWF / Copernicus Atmosphere Monitoring Service",
        "tier": "institutional_operational",   // institutional_operational | academic_reproduction
        "resolution": "~0.4 derajat (~40 km)",
        "initialised_at": "2026-08-20T00:00:00Z"
      },
      "reader_note": "Ini keluaran model, bukan hasil pengukuran. Resolusinya kasar, jadi tidak bisa dipakai menilai paparan tingkat kelurahan."
    }
  ],

  "provenance": {
    "generated_by": {
      "notebook": "notebooks/01_karhutla_kalbar.ipynb",
      "commit": "a3f9c1e",
      "run_at": "2026-08-22T03:12:44Z",
      "environment": "environment.lock.yml",
      "run_url": "https://github.com/<org>/<repo>/actions/runs/123456"
    },
    "sources": [
      {
        "ref": "firms_viirs_nrt",
        "name": "NASA FIRMS VIIRS S-NPP/NOAA-20 Active Fire, NRT",
        "institution": "NASA LANCE / FIRMS",
        "endpoint": "https://firms.modaps.eosdis.nasa.gov/api/area/csv/...",
        "license": "Bebas dipakai, wajib atribusi NASA FIRMS",
        "attribution": "Data titik panas: NASA FIRMS (VIIRS)",
        "retrieved_at": "2026-08-22T03:05:10Z",
        "spatial_resolution": "375 m",
        "temporal_resolution": "beberapa kali per hari per satelit",
        "latency": "sekitar 3 jam",
        "record_count": 1842
      }
    ],
    "limitations": [
      "Titik panas adalah deteksi anomali termal, bukan konfirmasi kebakaran hutan. Tungku industri, obor gas, dan lahan pertanian juga terdeteksi.",
      "Piksel yang tertutup awan tidak terdeteksi, sehingga jumlah titik panas adalah batas bawah, bukan angka sebenarnya.",
      "Jumlah titik panas tidak sebanding dengan luas area terbakar. Satu kebakaran besar dapat menghasilkan sedikit titik, dan sebaliknya.",
      "Data NRT dapat direvisi oleh penyedia. Angka pada artikel ini adalah kondisi pada waktu pengambilan yang tercatat di atas.",
      "Field PM2.5 berasal dari model beresolusi sekitar 40 km, jadi tidak menggambarkan variasi lokal."
    ],
    "freshness_threshold_hours": 24
  }
}
```

### Aturan yang ditegakkan oleh build

Validator skema dijalankan sebagai bagian pipeline, dan build gagal bila:

- `provenance.limitations` kosong.
- Ada layer yang `source_ref`-nya tidak ada di `provenance.sources`.
- Ada sumber tanpa `license` atau tanpa `retrieved_at`.
- Ada layer dengan `evidence_type: "model"` tapi tanpa blok `model`.
- Ada blok `model` tanpa `tier`.
- Ada `model.tier` bernilai `academic_reproduction` tanpa entri `provenance.code_references`
  dan tanpa `authoritative_source` yang menyebut lembaga berwenang.

Dua aturan terakhir yang secara mekanis mencegah kesalahan paling berbahaya bagi platform
ini: menyajikan keluaran model seolah hasil pengukuran, dan menyajikan reproduksi metode
akademik seolah peringatan resmi.

### Atribusi kode pihak ketiga

Provenance memisahkan sumber **data** dari sumber **kode**, karena keduanya punya rezim
lisensi yang berbeda:

```jsonc
"code_references": [
  {
    "ref": "peatfr",
    "name": "peatfr: Risk for Fire on the PeatLand",
    "author": "Melly Guslaini",
    "url": "https://github.com/mellygsln/peatfr",
    "commit": "<sha yang dipakai>",
    "language": "R",
    "license": "MIT dinyatakan di DESCRIPTION, tetapi berkas LICENSE tidak ada di repo",
    "license_status": "unconfirmed",
    "role": "Perhitungan Peat Fire Vulnerability Index dan imputasi deret waktu"
  }
]
```

### `evidence_type` sebagai pembeda visual

Nilai `observation` dan `model` bukan sekadar metadata. Lapis sajian wajib merender
keduanya berbeda: layer model diberi tekstur atau tepi kabur dan label "MODEL" pada
legenda, layer observasi diberi tepi tegas. Pembaca harus bisa membedakan keduanya tanpa
membaca teks.

---

## Desain Multi-Bencana

Platform ini bukan platform karhutla. Karhutla hanya vertikal pertama. Yang membuat
vertikal kedua murah adalah kontrak artefak: selama sebuah analisis menghasilkan
`dataset.json` yang valid, lapis sajian tidak perlu tahu itu kebakaran, gempa, atau banjir.

### Jenis layer yang didukung

Kontrak wajib mencakup seluruh bentuk geometri sejak awal, supaya tidak ada bencana yang
memaksa penambahan format baru:

| `kind` | Contoh pemakaian |
| --- | --- |
| `point` | Titik panas, episentrum gempa, lokasi pos pengungsian |
| `line` | Kontur guncangan MMI, jalur sungai, jalan terputus |
| `polygon` | Kabupaten menurut jumlah penduduk terpapar, area terbakar, area genangan |
| `raster_frames` | PM2.5 per jam, tinggi genangan per hari |

`polygon` adalah yang paling banyak dipakai untuk pertanyaan "wilayah mana paling
terdampak", karena jawabannya hampir selalu berupa peta koroplet unit administratif.

### Profil bencana

Satu berkas `hazard_profiles.yml` mendefinisikan perilaku per jenis bencana, sehingga
menambah bencana adalah menambah entri konfigurasi, bukan menulis kode baru:

```yaml
karhutla:
  label: "Kebakaran hutan dan lahan"
  trigger: scheduled           # scheduled | event_triggered
  schedule_cron: "0 22 * * *"  # UTC
  freshness_threshold_hours: 24
  sources: [firms_viirs_nrt, s5p_aai, cams_forecast, era5]
  authoritative_source: "KLHK dan BMKG"
  default_limitations:
    - "Titik panas adalah deteksi anomali termal, bukan konfirmasi kebakaran hutan."
    - "Piksel tertutup awan tidak terdeteksi, jadi jumlah titik panas adalah batas bawah."

gempa:
  label: "Gempa bumi"
  trigger: event_triggered
  watch_cron: "*/30 * * * *"   # hanya memantau, tidak menerbitkan
  watch_threshold: { min_magnitude: 5.5, bbox: [95, -11, 141, 6] }
  freshness_threshold_hours: 6
  sources: [usgs_event, usgs_shakemap, usgs_pager, worldpop, adm_bps, bnpb_dibi, bmkg]
  authoritative_source: "BMKG"
  default_limitations:
    - "Intensitas guncangan bukan kerusakan. Kerusakan bergantung pada kualitas bangunan."
    - "Penduduk terpapar bukan penduduk terdampak. Paparan hanya menghitung siapa yang merasakan guncangan pada intensitas tertentu."
    - "ShakeMap direvisi selama beberapa jam sampai hari setelah gempa seiring masuknya data seismik tambahan."
    - "Magnitudo dan kedalaman menurut BMKG dan USGS dapat berbeda karena jaringan sensor dan metode yang berbeda."
```

### Dua mode pemicu

Ini perbedaan struktural terpenting antar bencana, dan mudah terlewat:

**Karhutla adalah masalah pemantauan.** Tidak ada satu momen "kejadian". Datanya mengalir
terus, pipeline berjalan menurut jadwal.

**Gempa adalah masalah kejadian.** Ada satu momen, satu identitas kejadian, dan analisisnya
dijalankan sekali untuk kejadian itu. Jadwal tetap tidak masuk akal di sini.

Konsekuensinya, untuk bencana `event_triggered` ada dua workflow terpisah dengan tanggung
jawab yang berbeda:

1. **Pemantau.** Berjalan tiap 30 menit, memeriksa USGS untuk gempa di atas ambang di dalam
   bbox Indonesia. Jika ada, ia **hanya membuka GitHub Issue** berisi ID kejadian dan
   tautannya. Ia tidak menerbitkan apa pun.
2. **Penganalisis.** Dipicu manual lewat `workflow_dispatch` dengan parameter ID kejadian,
   setelah manusia memutuskan kejadian itu layak diberitakan.

Pemisahan ini disengaja dan diwajibkan Requirement 10.6. Menerbitkan artikel gempa secara
otomatis tanpa narasi manusia akan menghasilkan tulisan hampa pada kejadian yang tidak
penting, dan pada kejadian besar berisiko menerbitkan angka mentah tanpa konteks. Otomasi
di sini bertugas memberi tahu, bukan memutuskan.

### Lapis analisis boleh berbeda bahasa

Karena kontraknya berupa berkas JSON dan GeoJSON, bukan pemanggilan fungsi, produsen artefak
boleh ditulis dalam bahasa apa pun. Python adalah baku, tetapi skrip R yang menulis
`dataset.json` valid adalah produsen yang sah sepenuhnya.

Implementasinya di CI: langkah terpisah memakai `r-lib/actions/setup-r`, menjalankan skrip R,
lalu langkah Python berikutnya memvalidasi keluarannya dengan validator yang sama. Tidak ada
jalur khusus, tidak ada pengecualian validasi.

Ini yang membuat repo pihak ketiga berbasis R dapat dipakai tanpa menerjemahkan ulang
kodenya, dan tanpa risiko hasil terjemahan menyimpang dari aslinya.

---

## Vertikal Kedua: Gempa dan Wilayah Terdampak

Pertanyaan "wilayah mana paling terdampak gempa NTT" tampak sederhana tetapi mengandung
ambiguitas yang justru menjadi inti nilai edukatif platform ini. Ada empat hal berbeda yang
sering disebut "terdampak":

| Konsep | Artinya | Sumber |
| --- | --- | --- |
| Intensitas guncangan | Seberapa kuat tanah berguncang | USGS ShakeMap (MMI) |
| Penduduk terpapar | Berapa orang berada di area guncangan tertentu | ShakeMap x data populasi |
| Perkiraan kerusakan | Perkiraan model atas kerusakan struktur | USGS PAGER |
| Dampak terverifikasi | Korban, pengungsi, bangunan rusak yang tercatat | BNPB, pemda |

Keempatnya berbeda dan tidak boleh dipertukarkan. Guncangan kuat di laut atau di wilayah
tanpa penduduk tidak menghasilkan dampak. Guncangan sedang di wilayah padat dengan bangunan
rentan bisa sangat merusak. Artikel wajib menyatakan yang mana yang sedang ditampilkan.

### Alur analisis

```
USGS event API (ID kejadian, magnitudo, kedalaman, episentrum)
        │
        ├─► ShakeMap: grid MMI  ──┐
        │                          ├─► statistik zonal ─► penduduk terpapar
        ├─► WorldPop / GHSL     ──┤    per kabupaten       per kelas MMI
        │   (raster populasi)      │
        └─► Batas administrasi  ──┘
            (BPS / Kemendagri)
        │
        ├─► PAGER: paparan populasi per kelas MMI (pembanding lembaga)
        ├─► BMKG: parameter gempa versi otoritas nasional (pembanding)
        └─► BNPB DIBI: dampak terverifikasi (pembanding lapangan)
```

Keluarannya: layer `polygon` berisi kabupaten dengan atribut jumlah penduduk per kelas MMI,
layer `point` untuk episentrum, dan layer `line` untuk kontur MMI. Semuanya sudah didukung
kontrak tanpa perubahan.

### Silang periksa sebagai bahan berita

Angka hasil statistik zonal sendiri dibandingkan dengan angka PAGER. Kalau berbeda, itu
bukan kegagalan, itu bahan tulisan: perbedaannya berasal dari dataset populasi dan metode
agregasi yang berbeda. Menampilkan dua angka dari dua metode beserta alasan perbedaannya
adalah pelajaran literasi data yang jauh lebih berharga daripada satu angka tunggal yang
tampak pasti.

Hal serupa berlaku untuk perbedaan magnitudo BMKG dan USGS. BMKG adalah otoritas resmi untuk
Indonesia, jadi artikel menyebut angka BMKG sebagai rujukan utama dan angka USGS sebagai
pembanding, sambil menjelaskan mengapa keduanya bisa berbeda.

### Revisi ShakeMap

ShakeMap diperbarui berulang kali dalam jam sampai hari pertama. Ini kasus uji yang bagus
untuk Requirement 7: artefak lama tidak ditimpa, versi baru diterbitkan sebagai `v2` dengan
catatan koreksi yang terlihat, dan versi ShakeMap yang dipakai dicatat di provenance.

---

## Menilai peatfr sebagai Rujukan Tambahan

`github.com/mellygsln/peatfr` adalah paket R untuk prakiraan risiko kebakaran lahan gambut
tropis. Isinya: imputasi deret waktu yang rumpang dengan KNN, spline, linear, dan loess;
prakiraan dengan ARIMA berikut transformasi Box-Cox, LSTM, dan GRU; serta perhitungan Peat
Fire Vulnerability Index yang parameternya dioptimasi Nelder-Mead. Masukannya adalah deret
waktu tinggi muka air tanah, kelembapan tanah, curah hujan, dan suhu udara.

Ini relevan dan menarik. Tiga catatan sebelum dipakai:

**Status lisensinya belum bersih.** `DESCRIPTION` menyatakan `License: MIT` dan README
memasang lencana MIT, tetapi repo tidak memuat berkas `LICENSE`, dan GitHub API melaporkan
lisensi kosong. Niat penulisnya jelas permisif, tetapi MIT mensyaratkan teks lisensi beserta
pernyataan hak cipta agar sah didistribusikan. Untuk platform yang berjualan kredibilitas,
menyalin kode dalam kondisi ini tidak tepat. Langkah yang benar: hubungi penulisnya dan minta
berkas `LICENSE` ditambahkan. Sampai itu terjadi, statusnya `unconfirmed`, dan menurut
Requirement 11.2 kodenya tidak boleh disalin. Yang tetap boleh: membaca, menyebut, dan
merujuk metodenya, karena metode dan gagasan tidak dilindungi hak cipta.

**Masukan tersulitnya justru yang paling khas.** Curah hujan bisa dari CHIRPS, suhu dari
ERA5, kelembapan tanah dari SMAP atau ESA CCI. Tetapi tinggi muka air tanah gambut butuh
stasiun pemantauan darat, dan ketersediaan data terbuka untuk itu di Indonesia terbatas.
Sebelum berinvestasi ke integrasi ini, ketersediaan data muka air tanah harus diverifikasi
lebih dulu. Kalau tidak tersedia, paketnya tidak bisa dijalankan sesuai rancangan
aslinya, dan memaksakan proksi akan menghasilkan angka yang tampak resmi tapi tidak berdasar.

**Statusnya model akademik, bukan sistem peringatan.** Ini paket riset kecil, bukan sistem
operasional. Karena itu `model.tier` bernilai `academic_reproduction`, dan artikel wajib
menyatakan bahwa ini reproduksi metode yang dipublikasikan, bukan peringatan resmi, serta
menyebut KLHK dan BMKG sebagai pihak berwenang. Framing yang tepat bukan "risiko kebakaran
di wilayah X adalah tinggi", melainkan "kami mereproduksi metode indeks kerentanan dari
peneliti Y, inilah hasilnya, inilah asumsi dan batasnya".

Dengan framing itu, peatfr justru cocok untuk artikel bergenre penjelasan metode, yang
kekuatannya ada pada transparansi dan bukan pada otoritas prediksi.

### Kebijakan umum untuk repo pihak ketiga

Berlaku untuk peatfr dan repo mana pun sesudahnya:

1. Periksa berkas lisensi lebih dulu, bukan lencana di README. Lencana bukan lisensi.
2. Tanpa berkas lisensi, anggap semua hak dilindungi. Boleh dirujuk, tidak boleh disalin.
3. Jangan vendor kode ke dalam repo. Pasang sebagai dependensi pada commit terkunci, supaya
   batas kepemilikan tetap jelas dan versinya reproducible.
4. Catat di `provenance.code_references`, bukan dicampur ke daftar sumber data.
5. Sebut penulisnya di halaman artikel, bukan hanya di komentar kode.

---

## Sumber Data Tambahan untuk Vertikal Gempa

| Ref | Sumber | Kegunaan | Lisensi |
| --- | --- | --- | --- |
| `usgs_event` | USGS Earthquake API | Parameter gempa, ID kejadian | Domain publik |
| `usgs_shakemap` | USGS ShakeMap | Grid dan kontur intensitas MMI | Domain publik |
| `usgs_pager` | USGS PAGER | Paparan populasi per kelas MMI | Domain publik |
| `bmkg_gempa` | BMKG | Parameter gempa versi otoritas nasional | Perlu dikonfirmasi |
| `worldpop` | WorldPop | Raster populasi | CC BY |
| `adm_bps` | BPS / Kemendagri | Batas administrasi | Perlu dikonfirmasi |
| `bnpb_dibi` | BNPB DIBI | Dampak terverifikasi | Perlu dikonfirmasi |

Sumber USGS berada di domain publik, jadi paling ringan secara lisensi. Justru sumber dalam
negeri yang paling perlu diklarifikasi, dan itu harus diselesaikan sebelum artikel gempa
pertama terbit.

---

## Pendekatan Teknis untuk Asap

Sesuai posisi editorial, urutannya dari yang paling dapat dipertahankan:

**Tingkat 1, observasi.** Sentinel-5P TROPOMI UV Aerosol Index menangkap plume asap secara
langsung. Ini pengukuran, bukan prediksi, sehingga paling sulit dibantah. Ini yang menjadi
bukti utama keberadaan dan arah asap. Diakses lewat Copernicus Data Space, gratis dengan
registrasi.

**Tingkat 2, model lembaga.** CAMS global forecast menyediakan field PM2.5 dan AOD yang
sudah memperhitungkan emisi kebakaran dari GFAS. Platform memvisualkan dan menjelaskan
keluaran ECMWF, bukan membuat model sendiri. Diakses lewat Atmosphere Data Store, gratis
dengan registrasi, lisensi Copernicus dengan kewajiban atribusi.

**Tingkat 3, trajectory, ditunda.** Bila nanti dibutuhkan atribusi sumber, HYSPLIT dari
NOAA ARL menghasilkan trajektori maju dan mundur. Perlu dicatat untuk syarat open source:
HYSPLIT gratis dipakai tetapi distribusinya melalui registrasi dan bukan lisensi OSI.
Alternatif yang benar-benar open source adalah FLEXPART, berlisensi GPLv3, tetapi jauh
lebih berat disiapkan dan butuh field meteorologi sendiri. Keduanya di luar cakupan versi
pertama, dan tidak boleh dipakai tanpa peninjau yang berlatar sains atmosfer.

**Yang tidak akan dilakukan.** Menggambar panah dari titik panas mengikuti arah angin
permukaan lalu menyebutnya sebaran asap. Secara teknis itu salah, karena mengabaikan tinggi
injeksi plume, perbedaan arah angin per lapisan, dan turbulensi. Secara editorial itu fatal,
karena bertentangan dengan misi platform.

---

## Registri Sumber Data

Satu berkas terversi, `data_sources.yml`, menjadi rujukan tunggal. Notebook membaca dari
sini, sehingga lisensi dan atribusi tidak pernah ditulis ulang secara manual.

| Ref | Sumber | Kegunaan | Akses | Lisensi |
| --- | --- | --- | --- | --- |
| `firms_viirs_nrt` | NASA FIRMS VIIRS | Titik panas 375 m | API key gratis | Terbuka, wajib atribusi |
| `s5p_aai` | Sentinel-5P TROPOMI | Plume asap terobservasi | Copernicus Data Space | Copernicus, wajib atribusi |
| `cams_forecast` | CAMS global forecast | PM2.5, AOD | Atmosphere Data Store | Copernicus, wajib atribusi |
| `era5` | ERA5 reanalysis | Angin, kelembapan | Climate Data Store | Copernicus, wajib atribusi |
| `s2_l2a` | Sentinel-2 L2A | Citra area terbakar | Copernicus Data Space | Copernicus, wajib atribusi |
| `bmkg` | BMKG | Cuaca, peringatan | Portal publik | Perlu dikonfirmasi per endpoint |
| `bnpb_dibi` | BNPB DIBI | Riwayat kejadian bencana | Portal publik | Perlu dikonfirmasi |
| `ispu_klhk` | ISPU KLHK | Kualitas udara terukur | Portal publik | Perlu dikonfirmasi |
| `osm_protomaps` | OpenStreetMap via Protomaps | Basemap | Unduh ekstrak | ODbL, wajib atribusi |

Kolom lisensi yang bertanda "perlu dikonfirmasi" tidak boleh dipakai dalam artikel terbit
sebelum statusnya jelas. Ini konsekuensi langsung dari Requirement 8.

---

## Tumpukan Teknologi

Semua komponen perangkat lunak berlisensi permisif, kecuali yang ditandai.

**Analisis:** Python, Jupyter, papermill untuk eksekusi notebook terparameter, geopandas dan
shapely untuk vektor, xarray dan rioxarray untuk raster dan NetCDF, `cdsapi` untuk
Copernicus, pandera atau jsonschema untuk validasi artefak.

**Sajian:** Astro sebagai generator situs statis, MapLibre GL JS untuk peta. MapLibre dipilih
di atas Leaflet karena dukungan vector tile, PMTiles, dan animasi yang lebih mulus, dan di
atas Mapbox GL JS karena lisensinya tetap BSD. deck.gl ditambahkan hanya bila animasi
partikel benar-benar diperlukan.

**Basemap:** ini titik yang sering membuat proyek "gratis" jadi berbayar. Mapbox dan Google
menagih per pemuatan peta. Solusinya adalah ekstrak Indonesia dari basemap Protomaps dalam
format PMTiles, disimpan sendiri di R2. Satu berkas, tanpa tile server, tanpa kuota
permintaan pihak ketiga, dan tanpa biaya egress.

**Format artefak:** GeoJSON untuk vektor kecil, PMTiles untuk vektor besar, PNG per langkah
waktu untuk raster deret waktu.

Catatan tentang PNG untuk raster: ini pilihan pragmatis. COG lebih benar secara teknis,
tetapi membacanya di peramban butuh tile server seperti TiTiler, yang berarti proses yang
harus hidup terus, yang berarti tidak gratis 24 jam. PNG dengan `value_scale` yang
terdokumentasi mengorbankan kemampuan membaca nilai piksel secara presisi, dan itu
tradeoff yang diterima untuk versi pertama. Nilai pada titik-titik penting disediakan
terpisah sebagai GeoJSON titik agar pembaca tetap bisa mendapat angka.

---

## Anggaran Batas Gratis

| Layanan | Batas gratis relevan | Perkiraan pemakaian | Catatan |
| --- | --- | --- | --- |
| GitHub Actions | Tanpa kuota menit untuk repo publik | Beberapa menit per hari | Mensyaratkan repo publik |
| Cloudflare Pages | Bandwidth tak dibatasi, 20.000 berkas per situs, 500 build per bulan | Sekitar 50 berkas per artikel | Batas berkas adalah kendala nyata |
| Cloudflare R2 | 10 GB simpanan, 1 juta operasi tulis, 10 juta operasi baca per bulan, tanpa biaya egress | Basemap beberapa ratus MB | Tanpa egress adalah alasan utama memilih ini |
| GitHub repo | Ukuran repo wajar | Artefak kecil saja | Raster besar tidak masuk repo |

Kendala yang paling cepat tercapai adalah **20.000 berkas per situs di Pages**. Dengan
sekitar 50 berkas per artikel, batasnya sekitar 400 artikel. Konsekuensi desain: begitu
jumlah artikel mendekati 300, frame raster dipindahkan ke R2 dan Pages hanya menyimpan HTML
dan artefak vektor kecil. Struktur URL artefak karenanya dibuat dapat dikonfigurasi lewat
satu variabel base URL sejak awal, supaya pemindahan itu tidak memerlukan perubahan kode.

Batas 500 build per bulan setara sekitar 16 build per hari, cukup untuk pipeline harian
ditambah pekerjaan pengembangan.

### Portabilitas

Karena keluarannya hanya berkas statis, seluruh situs dapat dipindahkan ke GitHub Pages,
Netlify, Vercel, Codeberg Pages, atau server nginx sendiri dengan menyalin satu direktori.
Lock-in yang tersisa hanya `wrangler` untuk unggah ke R2, dan itu dapat digantikan klien
S3 apa pun karena R2 kompatibel S3. Ini jawaban untuk syarat "tanpa vendor lock-in": bukan
karena layanannya open source, tapi karena biaya pindahnya mendekati nol.

---

## Struktur Repositori

```
├── data_sources.yml            # registri sumber, lisensi, atribusi
├── environment.yml             # dependensi
├── environment.lock.yml        # versi terkunci
├── notebooks/
│   ├── 00_template.ipynb       # kerangka wajib tiap analisis
│   └── 01_karhutla_kalbar.ipynb
├── src/newsgis/
│   ├── sources/                # satu modul per sumber data
│   ├── provenance.py           # perakit dataset.json
│   ├── artifacts.py            # penulis atomik + penyederhana geometri
│   └── validate.py             # validator skema
├── schemas/dataset.schema.json
├── articles/                   # narasi dalam Markdown
├── web/                        # situs Astro
│   └── src/components/         # MapView, TimeSlider, ProvenanceBlock
├── public/data/                # artefak terbit
└── .github/workflows/
    ├── pipeline-karhutla.yml   # cron harian
    ├── deploy.yml
    └── freshness-check.yml     # cron mingguan, buka issue bila basi
```

Pemisahan `notebooks/` dan `src/` bersifat disengaja: notebook untuk narasi dan eksplorasi,
`src/` untuk logika yang perlu diuji dan dipakai ulang. Tanpa pemisahan ini, logika
pengambilan data akan tersalin ke banyak notebook dan mustahil dirawat satu orang.

---

## Mode Kegagalan dan Degradasi

| Kegagalan | Perilaku sistem | Yang dilihat pembaca |
| --- | --- | --- |
| Satu sumber data mati | Pipeline gagal bersih, artefak lama dipertahankan | Data lama dengan label umurnya |
| Kredensial kedaluwarsa | Pipeline gagal, issue dibuka | Data lama dengan label umurnya |
| Workflow di-auto-disable | Terdeteksi pemeriksaan kesegaran mingguan | Peringatan data basi |
| Artefak gagal validasi | Penerbitan ditahan | Versi terakhir yang valid |
| Nilai anomali di luar batas | Ditahan untuk peninjauan manusia | Versi terakhir yang valid |
| Peta gagal dirender di peramban | Fallback ke gambar statis | Narasi dan gambar statis |

Prinsipnya konsisten: **lebih baik menampilkan data lama yang diberi label jujur daripada
data baru yang belum tervalidasi.** Untuk platform yang menjual kredibilitas, kesegaran
adalah prioritas kedua setelah kebenaran.
