"""Klien sumber data, satu modul per sumber.

Setiap klien bertanggung jawab atas tiga hal dan tidak lebih:

1. Mengambil data mentah dari satu sumber.
2. Mengembalikannya dalam bentuk yang siap dianalisis.
3. Mengembalikan metadata pengambilan (waktu, jumlah rekaman, endpoint yang
   benar-benar dipanggil) supaya `ProvenanceBuilder` dapat mencatatnya.

Klien tidak melakukan analisis, tidak menulis artefak, dan tidak pernah
menuliskan lisensi atau atribusi secara literal. Metadata statis seperti itu
selalu berasal dari `data_sources.yml`.
"""
