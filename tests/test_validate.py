"""Pengujian validator.

Validator adalah gerbang build. Yang diuji di sini bukan bahwa artefak yang benar
lolos, melainkan bahwa artefak yang cacat benar-benar DITOLAK. Setiap penolakan di
bawah ini memetakan langsung ke satu acceptance criteria di requirements.md.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from newsgis.validate import DATASET_FILENAME, main, validate_path

HOTSPOT_GEOJSON = json.dumps(
    {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [109.33, -0.05]},
                "properties": {"frp": 12.4},
            }
        ],
    }
)

PNG_STUB = "stub"


@pytest.fixture
def valid_document(article, make_builder, reader_note) -> dict[str, Any]:
    builder = make_builder("karhutla", for_publication=False)
    builder.record_source("firms_viirs_nrt", record_count=1842)
    return {
        "schema_version": "1.0.0",
        "article": {**article, "published_at": "2026-08-22T04:00:00Z"},
        "layers": [
            {
                "id": "hotspot",
                "title": "Titik panas VIIRS",
                "kind": "point",
                "evidence_type": "observation",
                "source_refs": ["firms_viirs_nrt"],
                "reader_note": reader_note,
                "file": "hotspot.geojson",
                "style": {"palette": "viridis", "field": "frp", "unit": "MW"},
            }
        ],
        "provenance": builder.build(),
    }


@pytest.fixture
def check(write_dataset_dir):
    """Tulis dokumen lalu validasi dalam mode eksplorasi."""

    def _check(document: dict, *, files: dict[str, str] | None = None, publish: bool = False):
        payload = {"hotspot.geojson": HOTSPOT_GEOJSON}
        payload.update(files or {})
        dataset_dir = write_dataset_dir(document, files=payload)
        return validate_path(dataset_dir, for_publication=publish)

    return _check


def errors_text(result) -> str:
    return "\n".join(result.errors)


class TestArtefakSah:
    def test_dokumen_sah_lolos(self, valid_document, check) -> None:
        result = check(valid_document)
        assert result.ok, errors_text(result)


class TestKewajibanProvenance:
    def test_keterbatasan_kosong_ditolak(self, valid_document, check) -> None:
        """Requirement 2.3. Blok keterbatasan adalah pembeda utama platform ini."""
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["limitations"] = []
        result = check(doc)
        assert not result.ok
        assert "limitations" in errors_text(result)

    def test_keterbatasan_penampung_ditolak(self, valid_document, check) -> None:
        """'n/a' secara teknis tidak kosong, tetapi mengosongkan maknanya."""
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["limitations"] = ["n/a"]
        result = check(doc)
        assert not result.ok
        assert "too short" in errors_text(result) or "minLength" in errors_text(result)

    def test_sumber_kosong_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["sources"] = []
        assert not check(doc).ok

    def test_sumber_tanpa_lisensi_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        del doc["provenance"]["sources"][0]["license"]
        result = check(doc)
        assert not result.ok
        assert "license" in errors_text(result)

    def test_sumber_tanpa_waktu_pengambilan_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        del doc["provenance"]["sources"][0]["retrieved_at"]
        result = check(doc)
        assert not result.ok
        assert "retrieved_at" in errors_text(result)

    def test_pengambilan_di_masa_depan_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["sources"][0]["retrieved_at"] = "2099-01-01T00:00:00Z"
        result = check(doc)
        assert not result.ok
        assert "setelah run_at" in errors_text(result)


class TestIntegritasReferensial:
    def test_source_refs_menggantung_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["source_refs"] = ["sumber_hantu"]
        result = check(doc)
        assert not result.ok
        assert "tidak ada di provenance.sources" in errors_text(result)

    def test_berkas_layer_yang_hilang_ditolak(self, valid_document, write_dataset_dir) -> None:
        """Manifes menyebut berkas, tetapi berkasnya tidak ada di disk."""
        dataset_dir = write_dataset_dir(valid_document, files={})
        result = validate_path(dataset_dir, for_publication=False)
        assert not result.ok
        assert "tidak ada di" in errors_text(result)

    def test_id_layer_terduplikat_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"].append(copy.deepcopy(doc["layers"][0]))
        result = check(doc)
        assert not result.ok
        assert "terduplikat" in errors_text(result)


class TestPembedaanObservasiDanModel:
    def test_layer_model_tanpa_blok_model_ditolak(self, valid_document, check) -> None:
        """Kesalahan paling berbahaya bagi platform ini: keluaran model
        disajikan seolah hasil pengukuran."""
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["evidence_type"] = "model"
        result = check(doc)
        assert not result.ok
        assert "model" in errors_text(result)

    def test_blok_model_tanpa_tier_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["evidence_type"] = "model"
        doc["layers"][0]["model"] = {
            "name": "CAMS global forecast",
            "institution": "ECMWF",
        }
        result = check(doc)
        assert not result.ok
        assert "tier" in errors_text(result)

    def test_model_lembaga_yang_lengkap_diterima(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["evidence_type"] = "model"
        doc["layers"][0]["model"] = {
            "name": "CAMS global atmospheric composition forecast",
            "institution": "ECMWF / Copernicus Atmosphere Monitoring Service",
            "tier": "institutional_operational",
            "resolution": "~0,4 derajat",
            "initialised_at": "2026-08-20T00:00:00Z",
        }
        result = check(doc)
        assert result.ok, errors_text(result)

    def test_reproduksi_akademik_tanpa_lembaga_berwenang_ditolak(
        self, valid_document, check
    ) -> None:
        """Requirement 11.6: reproduksi metode akademik bukan peringatan resmi."""
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["evidence_type"] = "model"
        doc["layers"][0]["model"] = {
            "name": "Peat Fire Vulnerability Index",
            "institution": "peatfr",
            "tier": "academic_reproduction",
        }
        result = check(doc)
        assert not result.ok
        assert "authoritative_source" in errors_text(result)

    def test_reproduksi_akademik_tanpa_atribusi_kode_ditolak(
        self, valid_document, check
    ) -> None:
        """Requirement 11.4: penulis metode yang direproduksi harus tercatat."""
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["evidence_type"] = "model"
        doc["layers"][0]["model"] = {
            "name": "Peat Fire Vulnerability Index",
            "institution": "peatfr",
            "tier": "academic_reproduction",
            "authoritative_source": "KLHK dan BMKG",
        }
        result = check(doc)
        assert not result.ok
        assert "code_references" in errors_text(result)

    def test_reproduksi_akademik_lengkap_diterima(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["evidence_type"] = "model"
        doc["layers"][0]["model"] = {
            "name": "Peat Fire Vulnerability Index",
            "institution": "peatfr",
            "tier": "academic_reproduction",
            "authoritative_source": "KLHK dan BMKG",
        }
        doc["provenance"]["code_references"] = [
            {
                "ref": "peatfr",
                "name": "peatfr: Risk for Fire on the PeatLand",
                "author": "Melly Guslaini",
                "url": "https://github.com/mellygsln/peatfr",
                "license": "MIT",
                "license_status": "confirmed",
                "role": "Perhitungan indeks kerentanan kebakaran gambut",
            }
        ]
        result = check(doc)
        assert result.ok, errors_text(result)


class TestEdukasiWajib:
    def test_layer_tanpa_reader_note_ditolak(self, valid_document, check) -> None:
        """reader_note wajib. Inilah yang memaksa misi edukasi terpenuhi
        di setiap layer, bukan hanya di pengantar artikel."""
        doc = copy.deepcopy(valid_document)
        del doc["layers"][0]["reader_note"]
        result = check(doc)
        assert not result.ok
        assert "reader_note" in errors_text(result)

    def test_reader_note_terlalu_pendek_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["reader_note"] = "titik panas"
        assert not check(doc).ok


class TestKewajaranGeografis:
    def test_bbox_terbalik_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["article"]["region"]["bbox"] = [114.3, -3.1, 108.8, 1.7]
        result = check(doc)
        assert not result.ok
        assert "lebih kecil dari timur" in errors_text(result)

    def test_lintang_terbalik_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["article"]["region"]["bbox"] = [108.8, 1.7, 114.3, -3.1]
        result = check(doc)
        assert not result.ok
        assert "lebih kecil dari utara" in errors_text(result)

    def test_bujur_di_luar_rentang_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["article"]["region"]["bbox"] = [200.0, -3.1, 220.0, 1.7]
        result = check(doc)
        assert not result.ok
        assert "bujur di luar rentang" in errors_text(result)

    def test_periode_kejadian_terbalik_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["article"]["event_period"] = {"start": "2026-08-21", "end": "2026-08-15"}
        result = check(doc)
        assert not result.ok
        assert "melewati end" in errors_text(result)


class TestPenamaanJalur:
    def test_versi_tidak_cocok_dengan_direktori_ditolak(
        self, valid_document, write_dataset_dir
    ) -> None:
        """Requirement 7.3: jalur artefak harus mencerminkan slug dan versi."""
        doc = copy.deepcopy(valid_document)
        dataset_dir = write_dataset_dir(
            doc, files={"hotspot.geojson": HOTSPOT_GEOJSON}, version=9
        )
        result = validate_path(dataset_dir, for_publication=False)
        assert not result.ok
        assert "seharusnya 'v1'" in errors_text(result)

    def test_slug_tidak_cocok_dengan_direktori_ditolak(
        self, valid_document, write_dataset_dir
    ) -> None:
        dataset_dir = write_dataset_dir(
            valid_document, files={"hotspot.geojson": HOTSPOT_GEOJSON}, slug="slug-lain"
        )
        result = validate_path(dataset_dir, for_publication=False)
        assert not result.ok
        assert "direktori induk" in errors_text(result)


class TestRasterDeretWaktu:
    def _raster_layer(self, reader_note: str, frames: list[dict]) -> dict:
        return {
            "id": "pm25",
            "title": "Perkiraan PM2.5 permukaan",
            "kind": "raster_frames",
            "evidence_type": "model",
            "source_refs": ["cams_forecast"],
            "reader_note": reader_note,
            "frames": frames,
            "bounds": [108.8, -3.1, 114.3, 1.7],
            "value_scale": {
                "min": 0,
                "max": 250,
                "unit": "ug/m3",
                "encoding": "linear_alpha",
            },
            "model": {
                "name": "CAMS global atmospheric composition forecast",
                "institution": "ECMWF / Copernicus",
                "tier": "institutional_operational",
            },
        }

    def test_frame_tidak_urut_ditolak(
        self, valid_document, check, reader_note, make_builder
    ) -> None:
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("cams_forecast")
        doc = copy.deepcopy(valid_document)
        doc["provenance"] = builder.build()
        doc["layers"] = [
            self._raster_layer(
                reader_note,
                [
                    {"t": "2026-08-20T06:00:00Z", "file": "frames/a.png"},
                    {"t": "2026-08-20T00:00:00Z", "file": "frames/b.png"},
                ],
            )
        ]
        result = check(
            doc, files={"frames/a.png": PNG_STUB, "frames/b.png": PNG_STUB}
        )
        assert not result.ok
        assert "urut menaik" in errors_text(result)

    def test_skala_nilai_terbalik_ditolak(
        self, valid_document, check, reader_note, make_builder
    ) -> None:
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("cams_forecast")
        layer = self._raster_layer(
            reader_note, [{"t": "2026-08-20T00:00:00Z", "file": "frames/a.png"}]
        )
        layer["value_scale"] = {
            "min": 250,
            "max": 0,
            "unit": "ug/m3",
            "encoding": "linear_alpha",
        }
        doc = copy.deepcopy(valid_document)
        doc["provenance"] = builder.build()
        doc["layers"] = [layer]
        result = check(doc, files={"frames/a.png": PNG_STUB})
        assert not result.ok
        assert "lebih kecil dari" in errors_text(result)

    def test_frame_yang_hilang_di_disk_ditolak(
        self, valid_document, check, reader_note, make_builder
    ) -> None:
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("cams_forecast")
        doc = copy.deepcopy(valid_document)
        doc["provenance"] = builder.build()
        doc["layers"] = [
            self._raster_layer(
                reader_note, [{"t": "2026-08-20T00:00:00Z", "file": "frames/hilang.png"}]
            )
        ]
        result = check(doc)
        assert not result.ok
        assert "hilang.png" in errors_text(result)


class TestValidasiSilangProfilBencana:
    def test_bencana_tak_dikenal_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["article"]["hazard"] = "meteor"
        result = check(doc)
        assert not result.ok
        assert "meteor" in errors_text(result)

    def test_ambang_kesegaran_yang_ditulis_tangan_ditolak(
        self, valid_document, check
    ) -> None:
        """Nilai ini harus berasal dari hazard_profiles.yml."""
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["freshness_threshold_hours"] = 999
        result = check(doc)
        assert not result.ok
        assert "hazard_profiles.yml" in errors_text(result)

    def test_sumber_di_luar_profil_bencana_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["sources"][0]["ref"] = "usgs_shakemap"
        doc["layers"][0]["source_refs"] = ["usgs_shakemap"]
        result = check(doc)
        assert not result.ok
        assert "tidak terdaftar pada profil" in errors_text(result)


class TestModeTerbit:
    def test_lisensi_belum_terkonfirmasi_ditolak_saat_terbit(
        self, valid_document, check
    ) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["sources"][0]["license_status"] = "unconfirmed"
        doc["provenance"]["generated_by"]["commit"] = "a" * 40
        doc["provenance"]["generated_by"]["environment"] = "environment.lock.yml"
        result = check(doc, publish=True)
        assert not result.ok
        assert "tidak boleh terbit" in errors_text(result)

    def test_commit_lokal_ditolak_saat_terbit(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["generated_by"]["environment"] = "environment.lock.yml"
        result = check(doc, publish=True)
        assert not result.ok
        assert "commit hash" in errors_text(result)

    def test_lingkungan_tanpa_lock_ditolak_saat_terbit(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["generated_by"]["commit"] = "a" * 40
        doc["provenance"]["generated_by"]["environment"] = "environment.yml"
        result = check(doc, publish=True)
        assert not result.ok
        assert "berkas lock" in errors_text(result)

    def test_kode_pihak_ketiga_belum_jelas_ditolak_saat_terbit(
        self, valid_document, check
    ) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["generated_by"]["commit"] = "a" * 40
        doc["provenance"]["generated_by"]["environment"] = "environment.lock.yml"
        doc["provenance"]["code_references"] = [
            {
                "ref": "peatfr",
                "name": "peatfr",
                "author": "Melly Guslaini",
                "url": "https://github.com/mellygsln/peatfr",
                "license": "MIT disebut di DESCRIPTION, berkas LICENSE tidak ada",
                "license_status": "unconfirmed",
                "role": "Perhitungan indeks kerentanan kebakaran gambut",
            }
        ]
        result = check(doc, publish=True)
        assert not result.ok
        assert "semua hak dilindungi" in errors_text(result)


class TestKetatnyaSkema:
    def test_field_tak_dikenal_ditolak(self, valid_document, check) -> None:
        """additionalProperties: false menangkap salah tulis nama field."""
        doc = copy.deepcopy(valid_document)
        doc["article"]["hazrd"] = "karhutla"
        result = check(doc)
        assert not result.ok
        assert "hazrd" in errors_text(result)

    def test_kind_tak_dikenal_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"][0]["kind"] = "heatmap"
        assert not check(doc).ok

    def test_layer_kosong_ditolak(self, valid_document, check) -> None:
        doc = copy.deepcopy(valid_document)
        doc["layers"] = []
        assert not check(doc).ok

    def test_slug_dengan_huruf_besar_ditolak(self, valid_document, write_dataset_dir) -> None:
        doc = copy.deepcopy(valid_document)
        doc["article"]["slug"] = "Karhutla-Kalbar"
        dataset_dir = write_dataset_dir(doc, files={"hotspot.geojson": HOTSPOT_GEOJSON})
        assert not validate_path(dataset_dir, for_publication=False).ok


class TestPenanganganBerkas:
    def test_dataset_json_yang_hilang_dilaporkan(self, tmp_path: Path) -> None:
        result = validate_path(tmp_path)
        assert not result.ok
        assert DATASET_FILENAME in errors_text(result)

    def test_json_rusak_dilaporkan(self, tmp_path: Path) -> None:
        target = tmp_path / DATASET_FILENAME
        target.write_text("{ bukan json valid", encoding="utf-8")
        result = validate_path(target)
        assert not result.ok
        assert "bukan JSON yang sah" in errors_text(result)


class TestAntarmukaCLI:
    def test_artefak_sah_keluar_nol(
        self, valid_document, write_dataset_dir, capsys
    ) -> None:
        dataset_dir = write_dataset_dir(
            valid_document, files={"hotspot.geojson": HOTSPOT_GEOJSON}
        )
        assert main([str(dataset_dir), "--explore"]) == 0
        assert "OK" in capsys.readouterr().out

    def test_artefak_cacat_keluar_bukan_nol(
        self, valid_document, write_dataset_dir, capsys
    ) -> None:
        doc = copy.deepcopy(valid_document)
        doc["provenance"]["limitations"] = []
        dataset_dir = write_dataset_dir(doc, files={"hotspot.geojson": HOTSPOT_GEOJSON})
        assert main([str(dataset_dir), "--explore"]) == 1
        assert "GAGAL" in capsys.readouterr().out

    def test_penelusuran_rekursif_menemukan_artefak(
        self, valid_document, write_dataset_dir, tmp_path, capsys
    ) -> None:
        write_dataset_dir(valid_document, files={"hotspot.geojson": HOTSPOT_GEOJSON})
        assert main([str(tmp_path), "--explore"]) == 0
        assert "1 artefak diperiksa" in capsys.readouterr().out

    def test_akar_tanpa_artefak_dilaporkan(self, tmp_path, capsys) -> None:
        assert main([str(tmp_path), "--explore"]) == 1
        assert "tidak ada dataset.json" in capsys.readouterr().out
