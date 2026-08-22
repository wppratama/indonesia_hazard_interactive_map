"""Pengujian profil bencana.

Profil bencana adalah mekanisme yang membuat platform ini multi-bencana tanpa kode
khusus per bencana. Yang diuji di sini terutama validasi silang ke registri sumber,
karena profil yang menyebut sumber tak dikenal harus gagal saat dimuat, bukan saat
notebook sedang berjalan di CI.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from newsgis.hazards import (
    HazardProfileError,
    HazardRegistry,
    SourceRegistry,
)


def write_profiles(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "hazard_profiles.yml"
    path.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return path


BASE_SCHEDULED = {
    "label": "Uji Terjadwal",
    "trigger": "scheduled",
    "schedule_cron": "0 22 * * *",
    "freshness_threshold_hours": 24,
    "authoritative_source": "Lembaga Uji",
    "sources": ["firms_viirs_nrt"],
}

BASE_EVENT = {
    "label": "Uji Kejadian",
    "trigger": "event_triggered",
    "watch_cron": "*/30 * * * *",
    "watch_threshold": {"min_magnitude": 5.5, "bbox": [95.0, -11.0, 141.0, 6.0]},
    "freshness_threshold_hours": 6,
    "authoritative_source": "BMKG",
    "sources": ["usgs_event"],
}


class TestProfilNyata:
    def test_karhutla_adalah_masalah_pemantauan(self, hazards: HazardRegistry) -> None:
        profile = hazards.get("karhutla")
        assert profile.is_scheduled
        assert not profile.is_event_triggered
        assert profile.schedule_cron

    def test_gempa_adalah_masalah_kejadian(self, hazards: HazardRegistry) -> None:
        profile = hazards.get("gempa")
        assert profile.is_event_triggered
        assert not profile.is_scheduled
        assert profile.watch_threshold is not None
        assert profile.watch_threshold.min_magnitude == 5.5

    def test_bbox_pemantau_gempa_mencakup_indonesia(self, hazards: HazardRegistry) -> None:
        bbox = hazards.get("gempa").watch_threshold.bbox
        assert bbox is not None
        west, south, east, north = bbox
        # Jakarta dan Kupang harus masuk, kalau tidak pemantau melewatkan kejadian.
        for lon, lat in ((106.8, -6.2), (123.6, -10.2), (95.3, 5.5), (140.7, -2.5)):
            assert west <= lon <= east and south <= lat <= north

    def test_setiap_profil_menyebut_lembaga_berwenang(self, hazards: HazardRegistry) -> None:
        """Requirement 11.6 bergantung pada field ini."""
        for key, profile in hazards.profiles.items():
            assert profile.authoritative_source.strip(), f"{key}: lembaga berwenang kosong"

    def test_gempa_memisahkan_konsep_guncangan_dan_dampak(
        self, hazards: HazardRegistry
    ) -> None:
        """Inti nilai edukatif vertikal gempa ada di keterbatasan bawaan ini."""
        gabungan = " ".join(hazards.get("gempa").default_limitations).lower()
        assert "bukan kerusakan" in gabungan
        assert "bukan penduduk terdampak" in gabungan


class TestValidasiSilang:
    def test_sumber_tak_dikenal_ditolak(
        self, tmp_path: Path, registry: SourceRegistry
    ) -> None:
        profile = {**BASE_SCHEDULED, "sources": ["sumber_hantu"]}
        path = write_profiles(tmp_path, {"hazards": {"uji": profile}})
        with pytest.raises(HazardProfileError, match="sumber_hantu"):
            HazardRegistry.load(path, source_registry=registry)

    def test_profil_tanpa_sumber_ditolak(
        self, tmp_path: Path, registry: SourceRegistry
    ) -> None:
        profile = {**BASE_SCHEDULED, "sources": []}
        path = write_profiles(tmp_path, {"hazards": {"uji": profile}})
        with pytest.raises(HazardProfileError, match="minimal satu sumber"):
            HazardRegistry.load(path, source_registry=registry)


class TestValidasiPemicu:
    def test_trigger_tidak_sah_ditolak(
        self, tmp_path: Path, registry: SourceRegistry
    ) -> None:
        profile = {**BASE_SCHEDULED, "trigger": "kadang-kadang"}
        path = write_profiles(tmp_path, {"hazards": {"uji": profile}})
        with pytest.raises(HazardProfileError, match="trigger"):
            HazardRegistry.load(path, source_registry=registry)

    def test_terjadwal_tanpa_cron_ditolak(
        self, tmp_path: Path, registry: SourceRegistry
    ) -> None:
        profile = {k: v for k, v in BASE_SCHEDULED.items() if k != "schedule_cron"}
        path = write_profiles(tmp_path, {"hazards": {"uji": profile}})
        with pytest.raises(HazardProfileError, match="schedule_cron"):
            HazardRegistry.load(path, source_registry=registry)

    def test_berbasis_kejadian_tanpa_ambang_ditolak(
        self, tmp_path: Path, registry: SourceRegistry
    ) -> None:
        """Tanpa ambang, pemantau akan melaporkan setiap gempa kecil dan
        membanjiri pemelihara dengan issue."""
        profile = {k: v for k, v in BASE_EVENT.items() if k != "watch_threshold"}
        path = write_profiles(tmp_path, {"hazards": {"uji": profile}})
        with pytest.raises(HazardProfileError, match="watch_threshold"):
            HazardRegistry.load(path, source_registry=registry)

    def test_bbox_salah_bentuk_ditolak(
        self, tmp_path: Path, registry: SourceRegistry
    ) -> None:
        profile = {
            **BASE_EVENT,
            "watch_threshold": {"min_magnitude": 5.5, "bbox": [95.0, -11.0, 141.0]},
        }
        path = write_profiles(tmp_path, {"hazards": {"uji": profile}})
        with pytest.raises(HazardProfileError, match="empat angka"):
            HazardRegistry.load(path, source_registry=registry)

    def test_profil_berbasis_kejadian_yang_sah_diterima(
        self, tmp_path: Path, registry: SourceRegistry
    ) -> None:
        path = write_profiles(tmp_path, {"hazards": {"uji": BASE_EVENT}})
        loaded = HazardRegistry.load(path, source_registry=registry)
        assert loaded.get("uji").is_event_triggered

    def test_bencana_tak_dikenal_menyebut_yang_tersedia(
        self, hazards: HazardRegistry
    ) -> None:
        with pytest.raises(HazardProfileError, match="karhutla"):
            hazards.get("meteor")
