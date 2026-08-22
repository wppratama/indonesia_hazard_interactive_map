"""Pengujian penulis artefak.

Tiga jaminan yang diuji: atomik, tidak menimpa, dan penyederhanaan tercatat.
Yang paling penting justru pengujian jalur gagal, karena artefak separuh jadi di
lokasi terbit lebih buruk daripada tidak menerbitkan apa pun.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from newsgis.artifacts import (
    ArtifactError,
    RasterFrame,
    RasterFramesLayer,
    VectorLayer,
    write_dataset,
)


def staging_dirs(base: Path) -> list[Path]:
    return [p for p in base.glob(".staging-*")]


def read_dataset(dataset_dir: Path) -> dict:
    return json.loads((dataset_dir / "dataset.json").read_text(encoding="utf-8"))


@pytest.fixture
def hotspot_layer(point_geojson, reader_note) -> VectorLayer:
    return VectorLayer(
        id="hotspot",
        title="Titik panas VIIRS",
        kind="point",
        evidence_type="observation",
        source_refs="firms_viirs_nrt",
        reader_note=reader_note,
        geojson=point_geojson,
        style={"palette": "viridis", "field": "frp", "unit": "MW"},
    )


@pytest.fixture
def ready_builder(make_builder):
    builder = make_builder("karhutla", for_publication=False)
    builder.record_source("firms_viirs_nrt", record_count=2)
    return builder


class TestPenulisanBerhasil:
    def test_artefak_tertulis_di_jalur_berversi(
        self, article, hotspot_layer, ready_builder, tmp_path
    ) -> None:
        target = write_dataset(
            article=article,
            layers=[hotspot_layer],
            provenance=ready_builder,
            base_dir=tmp_path,
        )
        assert target == tmp_path / "karhutla-kalbar-2026-08" / "v1"
        assert (target / "dataset.json").is_file()
        assert (target / "hotspot.geojson").is_file()

    def test_manifes_memuat_layer_dan_provenance(
        self, article, hotspot_layer, ready_builder, tmp_path
    ) -> None:
        target = write_dataset(
            article=article,
            layers=[hotspot_layer],
            provenance=ready_builder,
            base_dir=tmp_path,
        )
        doc = read_dataset(target)
        assert doc["layers"][0]["id"] == "hotspot"
        assert doc["layers"][0]["file"] == "hotspot.geojson"
        assert doc["provenance"]["sources"][0]["ref"] == "firms_viirs_nrt"
        assert doc["provenance"]["limitations"]

    def test_published_at_terisi_otomatis(
        self, article, hotspot_layer, ready_builder, tmp_path
    ) -> None:
        target = write_dataset(
            article=article,
            layers=[hotspot_layer],
            provenance=ready_builder,
            base_dir=tmp_path,
        )
        assert read_dataset(target)["article"]["published_at"].endswith("Z")

    def test_tidak_ada_sisa_staging_setelah_berhasil(
        self, article, hotspot_layer, ready_builder, tmp_path
    ) -> None:
        write_dataset(
            article=article,
            layers=[hotspot_layer],
            provenance=ready_builder,
            base_dir=tmp_path,
        )
        assert not staging_dirs(tmp_path)

    def test_koordinat_dibulatkan(
        self, article, hotspot_layer, ready_builder, tmp_path
    ) -> None:
        """Pembulatan 6 desimal kira-kira 11 cm, jauh di bawah resolusi 375 m,
        jadi tidak menghilangkan informasi bermakna."""
        target = write_dataset(
            article=article,
            layers=[hotspot_layer],
            provenance=ready_builder,
            base_dir=tmp_path,
        )
        payload = json.loads((target / "hotspot.geojson").read_text(encoding="utf-8"))
        lon, lat = payload["features"][0]["geometry"]["coordinates"]
        assert lon == 109.331235
        assert lat == -0.051235


class TestTidakMenimpa:
    def test_versi_yang_sudah_ada_ditolak(
        self, article, hotspot_layer, make_builder, tmp_path
    ) -> None:
        """Requirement 7.1: artefak artikel yang sudah terbit tidak boleh ditimpa."""
        for _ in range(1):
            builder = make_builder("karhutla", for_publication=False)
            builder.record_source("firms_viirs_nrt")
            write_dataset(
                article=article,
                layers=[hotspot_layer],
                provenance=builder,
                base_dir=tmp_path,
            )

        builder2 = make_builder("karhutla", for_publication=False)
        builder2.record_source("firms_viirs_nrt")
        with pytest.raises(ArtifactError, match="sudah ada"):
            write_dataset(
                article=article,
                layers=[hotspot_layer],
                provenance=builder2,
                base_dir=tmp_path,
            )

    def test_pesan_galat_menyarankan_naikkan_versi(
        self, article, hotspot_layer, make_builder, tmp_path
    ) -> None:
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        write_dataset(
            article=article, layers=[hotspot_layer], provenance=builder, base_dir=tmp_path
        )
        builder2 = make_builder("karhutla", for_publication=False)
        builder2.record_source("firms_viirs_nrt")
        with pytest.raises(ArtifactError, match="Naikkan article.version"):
            write_dataset(
                article=article,
                layers=[hotspot_layer],
                provenance=builder2,
                base_dir=tmp_path,
            )

    def test_versi_baru_berdampingan_dengan_versi_lama(
        self, article, hotspot_layer, make_builder, tmp_path
    ) -> None:
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        v1 = write_dataset(
            article=article, layers=[hotspot_layer], provenance=builder, base_dir=tmp_path
        )
        builder2 = make_builder("karhutla", for_publication=False)
        builder2.record_source("firms_viirs_nrt")
        v2 = write_dataset(
            article={**article, "version": 2},
            layers=[hotspot_layer],
            provenance=builder2,
            base_dir=tmp_path,
        )
        assert v1.is_dir() and v2.is_dir()
        assert v1.name == "v1" and v2.name == "v2"


class TestGerbangValidasi:
    def test_artefak_cacat_tidak_diterbitkan(
        self, article, point_geojson, ready_builder, tmp_path
    ) -> None:
        """reader_note terlalu pendek. Artefak harus gagal DAN tidak tersisa."""
        bad_layer = VectorLayer(
            id="hotspot",
            title="Titik panas",
            kind="point",
            evidence_type="observation",
            source_refs="firms_viirs_nrt",
            reader_note="pendek",
            geojson=point_geojson,
        )
        with pytest.raises(ArtifactError, match="gagal validasi"):
            write_dataset(
                article=article,
                layers=[bad_layer],
                provenance=ready_builder,
                base_dir=tmp_path,
            )
        assert not (tmp_path / "karhutla-kalbar-2026-08" / "v1").exists()
        assert not staging_dirs(tmp_path)

    def test_source_refs_menggantung_dicegat_sebelum_terbit(
        self, article, point_geojson, ready_builder, reader_note, tmp_path
    ) -> None:
        bad_layer = VectorLayer(
            id="hotspot",
            title="Titik panas VIIRS",
            kind="point",
            evidence_type="observation",
            source_refs="sumber_hantu",
            reader_note=reader_note,
            geojson=point_geojson,
        )
        with pytest.raises(ArtifactError, match="gagal validasi"):
            write_dataset(
                article=article,
                layers=[bad_layer],
                provenance=ready_builder,
                base_dir=tmp_path,
            )
        assert not staging_dirs(tmp_path)

    def test_tanpa_layer_ditolak(self, article, ready_builder, tmp_path) -> None:
        with pytest.raises(ArtifactError, match="tanpa layer"):
            write_dataset(
                article=article, layers=[], provenance=ready_builder, base_dir=tmp_path
            )

    def test_article_tanpa_slug_ditolak(
        self, hotspot_layer, ready_builder, tmp_path
    ) -> None:
        with pytest.raises(ArtifactError, match="slug"):
            write_dataset(
                article={"version": 1},
                layers=[hotspot_layer],
                provenance=ready_builder,
                base_dir=tmp_path,
            )


class TestPenyederhanaanGeometri:
    def test_poligon_besar_disederhanakan_dan_dicatat(
        self, article, big_polygon_geojson, ready_builder, reader_note, tmp_path
    ) -> None:
        """Requirement 9.2: penyederhanaan harus dilakukan DAN dicatat."""
        layer = VectorLayer(
            id="paparan",
            title="Kabupaten menurut jumlah penduduk terpapar",
            kind="polygon",
            evidence_type="derived",
            source_refs="firms_viirs_nrt",
            reader_note=reader_note,
            geojson=big_polygon_geojson,
        )
        target = write_dataset(
            article=article,
            layers=[layer],
            provenance=ready_builder,
            base_dir=tmp_path,
            max_vector_bytes=200_000,
        )
        doc = read_dataset(target)
        simplified = doc["layers"][0].get("simplified")
        assert simplified is not None, "fakta penyederhanaan tidak tercatat di manifes"
        assert simplified["final_bytes"] < simplified["original_bytes"]
        assert simplified["tolerance_deg"] > 0

        gabungan = " ".join(doc["provenance"]["limitations"]).lower()
        assert "disederhanakan" in gabungan, "penyederhanaan tidak masuk keterbatasan"

    def test_berkas_hasil_di_bawah_ambang(
        self, article, big_polygon_geojson, ready_builder, reader_note, tmp_path
    ) -> None:
        layer = VectorLayer(
            id="paparan",
            title="Kabupaten menurut jumlah penduduk terpapar",
            kind="polygon",
            evidence_type="derived",
            source_refs="firms_viirs_nrt",
            reader_note=reader_note,
            geojson=big_polygon_geojson,
        )
        target = write_dataset(
            article=article,
            layers=[layer],
            provenance=ready_builder,
            base_dir=tmp_path,
            max_vector_bytes=200_000,
        )
        assert (target / "paparan.geojson").stat().st_size <= 200_000

    def test_jumlah_fitur_tidak_berubah(
        self, article, big_polygon_geojson, ready_builder, reader_note, tmp_path
    ) -> None:
        """Penyederhanaan mengubah bentuk, bukan jumlah. Menjatuhkan fitur akan
        memalsukan cakupan yang dikutip pembaca."""
        asli = len(big_polygon_geojson["features"])
        layer = VectorLayer(
            id="paparan",
            title="Kabupaten menurut jumlah penduduk terpapar",
            kind="polygon",
            evidence_type="derived",
            source_refs="firms_viirs_nrt",
            reader_note=reader_note,
            geojson=big_polygon_geojson,
        )
        target = write_dataset(
            article=article,
            layers=[layer],
            provenance=ready_builder,
            base_dir=tmp_path,
            max_vector_bytes=200_000,
        )
        payload = json.loads((target / "paparan.geojson").read_text(encoding="utf-8"))
        assert len(payload["features"]) == asli

    def test_layer_kecil_tidak_ditandai_disederhanakan(
        self, article, hotspot_layer, ready_builder, tmp_path
    ) -> None:
        target = write_dataset(
            article=article,
            layers=[hotspot_layer],
            provenance=ready_builder,
            base_dir=tmp_path,
        )
        assert "simplified" not in read_dataset(target)["layers"][0]

    def test_layer_titik_terlalu_besar_gagal_keras(
        self, article, point_geojson, ready_builder, reader_note, tmp_path
    ) -> None:
        """Menjatuhkan titik akan memalsukan jumlah titik panas yang dikutip
        pembaca, jadi penulis menolak alih-alih menyederhanakan diam-diam."""
        layer = VectorLayer(
            id="hotspot",
            title="Titik panas VIIRS",
            kind="point",
            evidence_type="observation",
            source_refs="firms_viirs_nrt",
            reader_note=reader_note,
            geojson=point_geojson,
        )
        with pytest.raises(ArtifactError, match="PMTiles"):
            write_dataset(
                article=article,
                layers=[layer],
                provenance=ready_builder,
                base_dir=tmp_path,
                max_vector_bytes=10,
            )
        assert not staging_dirs(tmp_path)


class TestRasterDeretWaktu:
    def test_frame_disalin_dan_dimanifeskan(
        self, article, make_builder, reader_note, tmp_path
    ) -> None:
        source_dir = tmp_path / "render"
        source_dir.mkdir()
        frames = []
        for hour in (0, 3):
            png = source_dir / f"pm25_{hour:02d}.png"
            png.write_bytes(b"\x89PNG stub")
            frames.append(RasterFrame(t=f"2026-08-20T{hour:02d}:00:00Z", source=png))

        layer = RasterFramesLayer(
            id="pm25",
            title="Perkiraan PM2.5 permukaan",
            evidence_type="model",
            source_refs="cams_forecast",
            reader_note=(
                "Ini keluaran model beresolusi sekitar 40 km, bukan hasil pengukuran, "
                "jadi tidak dapat dipakai menilai paparan tingkat kelurahan."
            ),
            frames=frames,
            bounds=[108.8, -3.1, 114.3, 1.7],
            value_scale={
                "min": 0,
                "max": 250,
                "unit": "ug/m3",
                "encoding": "linear_alpha",
            },
            model={
                "name": "CAMS global atmospheric composition forecast",
                "institution": "ECMWF / Copernicus Atmosphere Monitoring Service",
                "tier": "institutional_operational",
                "resolution": "~0,4 derajat",
            },
        )

        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("cams_forecast")
        target = write_dataset(
            article=article,
            layers=[layer],
            provenance=builder,
            base_dir=tmp_path / "out",
        )

        doc = read_dataset(target)
        manifest_frames = doc["layers"][0]["frames"]
        assert len(manifest_frames) == 2
        for frame in manifest_frames:
            assert frame["file"].startswith("frames/")
            assert (target / frame["file"]).is_file()

    def test_layer_tanpa_frame_ditolak(self, reader_note) -> None:
        with pytest.raises(ArtifactError, match="tidak ada frame"):
            RasterFramesLayer(
                id="pm25",
                title="PM2.5",
                evidence_type="model",
                source_refs="cams_forecast",
                reader_note=reader_note,
                frames=[],
                bounds=[108.8, -3.1, 114.3, 1.7],
                value_scale={
                    "min": 0,
                    "max": 250,
                    "unit": "ug/m3",
                    "encoding": "linear_alpha",
                },
            )

    def test_frame_menunjuk_berkas_yang_tidak_ada_ditolak(self, tmp_path: Path) -> None:
        with pytest.raises(ArtifactError, match="berkas tidak ada"):
            RasterFrame(t="2026-08-20T00:00:00Z", source=tmp_path / "hilang.png")


class TestValidasiLayer:
    def test_kind_tidak_sah_ditolak(self, point_geojson, reader_note) -> None:
        with pytest.raises(ArtifactError, match="kind"):
            VectorLayer(
                id="x",
                title="Uji",
                kind="raster_frames",
                evidence_type="observation",
                source_refs="firms_viirs_nrt",
                reader_note=reader_note,
                geojson=point_geojson,
            )

    def test_geojson_bukan_feature_collection_ditolak(self, reader_note) -> None:
        with pytest.raises(ArtifactError, match="FeatureCollection"):
            VectorLayer(
                id="x",
                title="Uji",
                kind="point",
                evidence_type="observation",
                source_refs="firms_viirs_nrt",
                reader_note=reader_note,
                geojson={"type": "Feature", "geometry": None, "properties": {}},
            )

    def test_nama_berkas_default_dari_id(self, point_geojson, reader_note) -> None:
        layer = VectorLayer(
            id="hotspot",
            title="Uji",
            kind="point",
            evidence_type="observation",
            source_refs="firms_viirs_nrt",
            reader_note=reader_note,
            geojson=point_geojson,
        )
        assert layer.filename == "hotspot.geojson"

    def test_jumlah_fitur_dilaporkan(self, point_geojson, reader_note) -> None:
        layer = VectorLayer(
            id="hotspot",
            title="Uji",
            kind="point",
            evidence_type="observation",
            source_refs="firms_viirs_nrt",
            reader_note=reader_note,
            geojson=point_geojson,
        )
        assert layer.feature_count == 2
