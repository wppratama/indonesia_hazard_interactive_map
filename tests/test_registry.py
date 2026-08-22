"""Pengujian registri sumber data.

Fokusnya satu: registri harus *fail closed*. Sumber yang lisensinya belum jelas
tidak boleh lolos ke artikel terbit hanya karena penelepon lupa menyatakan mode.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from newsgis.sources.registry import (
    RegistryError,
    SourceRegistry,
    UnconfirmedLicenseError,
)


def write_registry(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "data_sources.yml"
    path.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return path


MINIMAL_SOURCE = {
    "name": "Sumber Uji",
    "institution": "Lembaga Uji",
    "url": "https://contoh.test/",
    "license": "Terbuka",
    "license_status": "confirmed",
    "attribution": "Data: Sumber Uji",
    "spatial_resolution": "1 km",
    "temporal_resolution": "harian",
    "latency": "1 jam",
}


class TestRegistriNyata:
    def test_registri_repo_dapat_dimuat(self, registry: SourceRegistry) -> None:
        assert len(registry) > 0

    def test_sumber_karhutla_utama_terkonfirmasi(self, registry: SourceRegistry) -> None:
        assert registry.get("firms_viirs_nrt").is_confirmed

    def test_sumber_dalam_negeri_masih_perlu_klarifikasi(
        self, registry: SourceRegistry
    ) -> None:
        """Bukan pengujian aspirasional. Ini mengunci fakta bahwa lisensi sumber
        dalam negeri belum diklarifikasi, supaya tidak terlupakan."""
        unconfirmed = registry.unconfirmed()
        assert "adm_bps" in unconfirmed
        assert "bnpb_dibi" in unconfirmed

    def test_sumber_berkredensial_menjelaskan_cara_memperolehnya(
        self, registry: SourceRegistry
    ) -> None:
        """Requirement 3.4: kredensial harus terdokumentasi cara mendapatkannya."""
        for ref, source in registry.sources.items():
            if source.credentials is not None:
                assert source.credentials.env, f"{ref}: daftar env kosong"
                assert len(source.credentials.how_to_get) > 30, (
                    f"{ref}: penjelasan cara memperoleh kredensial terlalu pendek"
                )

    def test_setiap_sumber_punya_atribusi_tidak_kosong(
        self, registry: SourceRegistry
    ) -> None:
        for ref, source in registry.sources.items():
            assert source.attribution.strip(), f"{ref}: atribusi kosong"


class TestFailClosed:
    def test_default_menolak_lisensi_belum_terkonfirmasi(
        self, registry: SourceRegistry
    ) -> None:
        with pytest.raises(UnconfirmedLicenseError):
            registry.get("adm_bps")

    def test_mode_eksplorasi_mengizinkan(self, registry: SourceRegistry) -> None:
        assert registry.get("adm_bps", for_publication=False).ref == "adm_bps"

    def test_pesan_galat_menyebut_jalan_keluarnya(self, registry: SourceRegistry) -> None:
        with pytest.raises(UnconfirmedLicenseError, match="confirmed"):
            registry.get("bmkg_gempa")

    def test_ref_tak_dikenal_menyebut_yang_tersedia(self, registry: SourceRegistry) -> None:
        with pytest.raises(RegistryError, match="firms_viirs_nrt"):
            registry.get("sumber_yang_tidak_ada")


class TestValidasiStruktur:
    def test_field_wajib_yang_hilang_terdeteksi_saat_memuat(self, tmp_path: Path) -> None:
        broken = {k: v for k, v in MINIMAL_SOURCE.items() if k != "license"}
        path = write_registry(tmp_path, {"sources": {"uji": broken}})
        with pytest.raises(RegistryError, match="license"):
            SourceRegistry.load(path)

    def test_license_status_tidak_sah_ditolak(self, tmp_path: Path) -> None:
        broken = {**MINIMAL_SOURCE, "license_status": "mungkin"}
        path = write_registry(tmp_path, {"sources": {"uji": broken}})
        with pytest.raises(RegistryError, match="license_status"):
            SourceRegistry.load(path)

    def test_kredensial_tanpa_penjelasan_ditolak(self, tmp_path: Path) -> None:
        broken = {**MINIMAL_SOURCE, "credentials": {"env": ["TOKEN"]}}
        path = write_registry(tmp_path, {"sources": {"uji": broken}})
        with pytest.raises(RegistryError, match="cara memperolehnya"):
            SourceRegistry.load(path)

    def test_registri_kosong_ditolak(self, tmp_path: Path) -> None:
        path = write_registry(tmp_path, {"sources": {}})
        with pytest.raises(RegistryError, match="tidak kosong"):
            SourceRegistry.load(path)

    def test_berkas_tidak_ada_ditolak(self, tmp_path: Path) -> None:
        with pytest.raises(RegistryError, match="tidak ditemukan"):
            SourceRegistry.load(tmp_path / "hilang.yml")


class TestEntriProvenance:
    def test_metadata_statis_berasal_dari_registri(self, registry: SourceRegistry) -> None:
        source = registry.get("firms_viirs_nrt")
        entry = source.provenance_entry(
            retrieved_at="2026-08-22T03:05:10Z", record_count=1842
        )
        assert entry["license"] == source.license
        assert entry["attribution"] == source.attribution
        assert entry["spatial_resolution"] == "375 m"
        assert entry["retrieved_at"] == "2026-08-22T03:05:10Z"
        assert entry["record_count"] == 1842

    def test_endpoint_default_ke_url_registri(self, registry: SourceRegistry) -> None:
        entry = registry.get("firms_viirs_nrt").provenance_entry(
            retrieved_at="2026-08-22T03:05:10Z"
        )
        assert entry["endpoint"] == registry.get("firms_viirs_nrt").url

    def test_endpoint_sebenarnya_menang_atas_default(self, registry: SourceRegistry) -> None:
        actual = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/KEY/VIIRS/..."
        entry = registry.get("firms_viirs_nrt").provenance_entry(
            retrieved_at="2026-08-22T03:05:10Z", endpoint=actual
        )
        assert entry["endpoint"] == actual

    def test_metadata_khas_sumber_dapat_ditambahkan(self, registry: SourceRegistry) -> None:
        entry = registry.get("usgs_shakemap").provenance_entry(
            retrieved_at="2026-08-22T03:05:10Z",
            extra={"shakemap_version": 7},
        )
        assert entry["shakemap_version"] == 7
