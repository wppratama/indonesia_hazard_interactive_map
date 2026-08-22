"""newsgis: lapis analisis untuk WebGIS berita Indonesia.

Peran paket ini adalah menghasilkan artefak statis yang mematuhi kontrak
`dataset.json`, lalu menegakkan kontrak itu sebagai gerbang build.

Prinsip yang dipegang seluruh modul di sini:

1. Notebook adalah produsen artefak. Situs web adalah konsumen artefak.
   Keduanya tidak pernah saling memanggil saat pembaca membuka halaman.
2. Provenance dirakit dari kode, bukan ditulis tangan, supaya isinya mustahil
   menyimpang dari data yang sebenarnya dipakai.
3. Artefak tanpa provenance lengkap tidak boleh terbit. Validator gagal keras.
"""

__version__ = "0.1.0"

SCHEMA_VERSION = "1.0.0"
