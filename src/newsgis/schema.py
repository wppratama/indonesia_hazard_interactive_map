"""Definisi kontrak artefak `dataset.json`.

Skema didefinisikan di sini sebagai sumber kebenaran tunggal, lalu diekspor ke
`schemas/dataset.schema.json` untuk konsumen di luar Python: build situs, integrasi
editor, dan produsen artefak berbahasa lain seperti R.

Ekspor ulang setelah mengubah skema:

    python -m newsgis.schema

Aturan yang TIDAK dapat dinyatakan di JSON Schema, karena bersifat lintas cabang
dokumen atau menyentuh sistem berkas, ditegakkan di `newsgis.validate`:

- `layer.source_ref` harus ada di `provenance.sources[].ref`
- berkas yang dirujuk layer harus benar-benar ada di disk
- `model.tier == academic_reproduction` mensyaratkan `provenance.code_references`
- kewajaran bbox dan `article.hazard` harus dikenal profil bencana
- larangan sumber berlisensi belum terkonfirmasi di mode terbit
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "dataset.schema.json"

JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"

LAYER_KINDS = ("point", "line", "polygon", "raster_frames")
VECTOR_KINDS = ("point", "line", "polygon")
EVIDENCE_TYPES = ("observation", "model", "derived")
MODEL_TIERS = ("institutional_operational", "academic_reproduction")

# Ambang panjang minimum untuk teks yang bermakna. Tujuannya menghalangi isian
# penampung seperti "n/a" atau "tidak ada" yang secara teknis lolos tetapi
# mengosongkan makna kewajiban provenance.
MEANINGFUL_TEXT_MIN = 20


def build_schema() -> dict[str, Any]:
    """Rakit kontrak artefak sebagai dokumen JSON Schema 2020-12."""
    bbox: dict[str, Any] = {
        "type": "array",
        "minItems": 4,
        "maxItems": 4,
        "items": {"type": "number"},
        "description": (
            "[barat, selatan, timur, utara] dalam EPSG:4326. "
            "Kewajaran urutan dan rentangnya diperiksa newsgis.validate."
        ),
    }

    return {
        "$schema": JSON_SCHEMA_DIALECT,
        "title": "Kontrak artefak WebGIS Berita Indonesia",
        "description": (
            "Manifes dan provenance satu artikel, disatukan dalam satu berkas. "
            "Penyatuan ini bukan soal kerapian melainkan konsistensi: keduanya ditulis "
            "dalam satu operasi atomik, sehingga mustahil terjadi kondisi di mana daftar "
            "layer sudah diperbarui tapi provenance masih menunjuk pengambilan lama."
        ),
        "type": "object",
        "required": ["schema_version", "article", "layers", "provenance"],
        "additionalProperties": False,
        "properties": {
            "schema_version": {"type": "string", "pattern": r"^\d+\.\d+\.\d+$"},
            "article": {"$ref": "#/$defs/article"},
            "layers": {
                "type": "array",
                "minItems": 1,
                "items": {"$ref": "#/$defs/layer"},
            },
            "provenance": {"$ref": "#/$defs/provenance"},
        },
        "$defs": {
            "article": {
                "type": "object",
                "required": [
                    "slug",
                    "version",
                    "title",
                    "hazard",
                    "region",
                    "event_period",
                    "published_at",
                ],
                "additionalProperties": False,
                "properties": {
                    "slug": {
                        "type": "string",
                        "pattern": r"^[a-z0-9]+(-[a-z0-9]+)*$",
                        "description": (
                            "Identitas stabil artikel. Menjadi bagian jalur artefak, "
                            "jadi tidak boleh berubah setelah terbit."
                        ),
                    },
                    "version": {
                        "type": "integer",
                        "minimum": 1,
                        "description": "Naik satu setiap koreksi. Versi lama tidak pernah ditimpa.",
                    },
                    "title": {"type": "string", "minLength": 10},
                    "hazard": {
                        "type": "string",
                        "description": (
                            "Kunci profil di hazard_profiles.yml. Divalidasi silang oleh "
                            "newsgis.validate, bukan oleh skema ini."
                        ),
                    },
                    "region": {"$ref": "#/$defs/region"},
                    "event_period": {"$ref": "#/$defs/eventPeriod"},
                    "published_at": {"type": "string", "format": "date-time"},
                    "event_id": {
                        "type": "string",
                        "description": (
                            "Identitas kejadian untuk bencana bertrigger event_triggered, "
                            "misalnya ID kejadian USGS."
                        ),
                    },
                },
            },
            "region": {
                "type": "object",
                "required": ["bbox"],
                "additionalProperties": False,
                "properties": {
                    "bbox": {"$ref": "#/$defs/bbox"},
                    "adm1": {"type": "string"},
                    "adm2": {"type": "string"},
                },
            },
            "bbox": bbox,
            "eventPeriod": {
                "type": "object",
                "required": ["start", "end"],
                "additionalProperties": False,
                "properties": {
                    "start": {"type": "string", "format": "date"},
                    "end": {"type": "string", "format": "date"},
                },
            },
            "layer": {
                "type": "object",
                "required": [
                    "id",
                    "title",
                    "kind",
                    "evidence_type",
                    "source_refs",
                    "reader_note",
                ],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "pattern": r"^[a-z0-9_]+$"},
                    "title": {"type": "string", "minLength": 3},
                    "kind": {
                        "enum": list(LAYER_KINDS),
                        "description": (
                            "Seluruh bentuk geometri didukung sejak awal supaya tidak ada "
                            "jenis bencana yang memaksa penambahan format baru."
                        ),
                    },
                    "evidence_type": {
                        "enum": list(EVIDENCE_TYPES),
                        "description": (
                            "Bukan sekadar metadata. Lapis sajian wajib merender observation "
                            "dan model secara berbeda, supaya pembaca dapat membedakannya "
                            "tanpa membaca teks."
                        ),
                    },
                    "source_ref": {
                        "type": "string",
                        "description": (
                            "DEPRECATED. Dipertahankan hanya untuk kompatibilitas mundur "
                            "dengan artefak versi lama. Pakai source_refs untuk artefak baru."
                        ),
                    },
                    "source_refs": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "description": (
                            "Satu atau lebih ref sumber yang menghasilkan layer ini. "
                            "Semua harus ada di provenance.sources[].ref. "
                            "Layer turunan seperti paparan penduduk gempa berasal dari "
                            "beberapa sumber sekaligus, dan kontrak ini mencatatnya "
                            "eksplisit alih-alih menyiasatinya lewat keterbatasan."
                        ),
                    },
                    "reader_note": {
                        "type": "string",
                        "minLength": MEANINGFUL_TEXT_MIN,
                        "description": (
                            "Wajib. Penjelasan singkat apa yang layer ini ukur dan apa yang "
                            "bukan. Inilah mekanisme yang memaksa misi edukasi terpenuhi di "
                            "setiap layer, bukan hanya di pengantar artikel."
                        ),
                    },
                    "file": {
                        "type": "string",
                        "description": (
                            "Jalur relatif terhadap direktori dataset. "
                            "Wajib untuk kind point, line, dan polygon."
                        ),
                    },
                    "frames": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "required": ["t", "file"],
                            "additionalProperties": False,
                            "properties": {
                                "t": {"type": "string", "format": "date-time"},
                                "file": {"type": "string"},
                            },
                        },
                    },
                    "bounds": {"$ref": "#/$defs/bbox"},
                    "value_scale": {"$ref": "#/$defs/valueScale"},
                    "style": {"$ref": "#/$defs/style"},
                    "model": {"$ref": "#/$defs/model"},
                    "simplified": {
                        "type": "object",
                        "description": (
                            "Terisi otomatis bila geometri disederhanakan karena melewati "
                            "ambang ukuran. Requirement 9.2 mewajibkan fakta itu dicatat."
                        ),
                        "required": ["tolerance_deg", "original_bytes", "final_bytes"],
                        "additionalProperties": False,
                        "properties": {
                            "tolerance_deg": {"type": "number", "exclusiveMinimum": 0},
                            "original_bytes": {"type": "integer", "minimum": 0},
                            "final_bytes": {"type": "integer", "minimum": 0},
                        },
                    },
                },
                "allOf": [
                    {
                        "if": {
                            "properties": {"kind": {"enum": list(VECTOR_KINDS)}},
                            "required": ["kind"],
                        },
                        "then": {"required": ["file"]},
                    },
                    {
                        "if": {
                            "properties": {"kind": {"const": "raster_frames"}},
                            "required": ["kind"],
                        },
                        "then": {"required": ["frames", "bounds", "value_scale"]},
                    },
                    {
                        # Aturan yang mencegah kesalahan paling berbahaya bagi platform
                        # ini: menyajikan keluaran model seolah hasil pengukuran.
                        "if": {
                            "properties": {"evidence_type": {"const": "model"}},
                            "required": ["evidence_type"],
                        },
                        "then": {"required": ["model"]},
                    },
                ],
            },
            "valueScale": {
                "type": "object",
                "required": ["min", "max", "unit", "encoding"],
                "additionalProperties": False,
                "properties": {
                    "min": {"type": "number"},
                    "max": {"type": "number"},
                    "unit": {"type": "string", "minLength": 1},
                    "encoding": {
                        "enum": ["linear_alpha", "linear_rgb", "categorical"],
                        "description": (
                            "Cara nilai dikodekan ke piksel PNG. Terdokumentasi supaya "
                            "pembaca tahu presisi apa yang dikorbankan."
                        ),
                    },
                },
            },
            "style": {
                "type": "object",
                "additionalProperties": True,
                "properties": {
                    "palette": {"type": "string"},
                    "field": {"type": "string"},
                    "unit": {"type": "string"},
                    "classes": {"type": "array", "items": {"type": "number"}},
                },
            },
            "model": {
                "type": "object",
                "required": ["name", "institution", "tier"],
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string", "minLength": 3},
                    "institution": {"type": "string", "minLength": 2},
                    "tier": {
                        "enum": list(MODEL_TIERS),
                        "description": (
                            "Bobot kredibilitas keduanya berbeda. institutional_operational "
                            "adalah model operasional lembaga resmi seperti CAMS dari ECMWF. "
                            "academic_reproduction adalah reproduksi metode akademik, yang "
                            "bukan peringatan resmi."
                        ),
                    },
                    "resolution": {"type": "string"},
                    "initialised_at": {"type": "string", "format": "date-time"},
                    "authoritative_source": {
                        "type": "string",
                        "minLength": 2,
                        "description": (
                            "Lembaga yang berwenang mengeluarkan peringatan resmi untuk "
                            "bencana ini. Wajib pada tier academic_reproduction."
                        ),
                    },
                },
                "allOf": [
                    {
                        # Aturan yang mencegah reproduksi metode akademik tampil
                        # seolah peringatan resmi.
                        "if": {
                            "properties": {"tier": {"const": "academic_reproduction"}},
                            "required": ["tier"],
                        },
                        "then": {"required": ["authoritative_source"]},
                    }
                ],
            },
            "provenance": {
                "type": "object",
                "required": [
                    "generated_by",
                    "sources",
                    "limitations",
                    "freshness_threshold_hours",
                ],
                "additionalProperties": False,
                "properties": {
                    "generated_by": {"$ref": "#/$defs/generatedBy"},
                    "sources": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"$ref": "#/$defs/sourceEntry"},
                    },
                    "code_references": {
                        "type": "array",
                        "items": {"$ref": "#/$defs/codeReference"},
                        "description": (
                            "Sumber KODE, dipisah dari sumber DATA karena rezim "
                            "lisensinya berbeda."
                        ),
                    },
                    "limitations": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"type": "string", "minLength": MEANINGFUL_TEXT_MIN},
                        "description": (
                            "Tidak boleh kosong. minLength menghalangi isian penampung "
                            "seperti 'tidak ada' atau 'n/a'."
                        ),
                    },
                    "freshness_threshold_hours": {"type": "integer", "minimum": 1},
                },
            },
            "generatedBy": {
                "type": "object",
                "required": ["notebook", "commit", "run_at", "environment"],
                "additionalProperties": False,
                "properties": {
                    "notebook": {"type": "string", "minLength": 3},
                    "commit": {"type": "string", "minLength": 7},
                    "run_at": {"type": "string", "format": "date-time"},
                    "environment": {"type": "string", "minLength": 3},
                    "run_url": {"type": "string"},
                    "runtime": {
                        "type": "string",
                        "description": (
                            "Bahasa dan versi produsen artefak, misalnya 'python 3.12' "
                            "atau 'R 4.4'. Kontrak ini poliglot."
                        ),
                    },
                },
            },
            "sourceEntry": {
                "type": "object",
                "required": [
                    "ref",
                    "name",
                    "institution",
                    "license",
                    "license_status",
                    "attribution",
                    "spatial_resolution",
                    "temporal_resolution",
                    "latency",
                    "retrieved_at",
                    "endpoint",
                ],
                # Dibiarkan permisif supaya metadata khas sumber tertentu, misalnya
                # versi ShakeMap yang dipakai, dapat dicatat tanpa mengubah skema.
                "additionalProperties": True,
                "properties": {
                    "ref": {"type": "string"},
                    "name": {"type": "string", "minLength": 3},
                    "institution": {"type": "string", "minLength": 2},
                    "license": {"type": "string", "minLength": 3},
                    "license_status": {"enum": ["confirmed", "unconfirmed"]},
                    "attribution": {"type": "string", "minLength": 3},
                    "spatial_resolution": {"type": "string"},
                    "temporal_resolution": {"type": "string"},
                    "latency": {"type": "string"},
                    "retrieved_at": {"type": "string", "format": "date-time"},
                    "endpoint": {"type": "string", "minLength": 3},
                    "record_count": {"type": "integer", "minimum": 0},
                },
            },
            "codeReference": {
                "type": "object",
                "required": [
                    "ref",
                    "name",
                    "author",
                    "url",
                    "license",
                    "license_status",
                    "role",
                ],
                "additionalProperties": False,
                "properties": {
                    "ref": {"type": "string"},
                    "name": {"type": "string", "minLength": 2},
                    "author": {"type": "string", "minLength": 2},
                    "url": {"type": "string"},
                    "commit": {"type": "string"},
                    "language": {"type": "string"},
                    "license": {"type": "string", "minLength": 3},
                    "license_status": {"enum": ["confirmed", "unconfirmed"]},
                    "role": {"type": "string", "minLength": 10},
                },
            },
        },
    }


DATASET_SCHEMA: dict[str, Any] = build_schema()


def export_schema(path: str | Path | None = None) -> Path:
    """Tulis skema ke berkas JSON untuk konsumen di luar Python."""
    target = Path(path) if path is not None else SCHEMA_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(build_schema(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return target


if __name__ == "__main__":
    written = export_schema()
    print(f"Skema diekspor ke {written}")
