"""Pengujian perakit provenance.

Requirement 2.2 mewajibkan provenance dihasilkan dari kode agar tidak dapat menyimpang
dari data yang sebenarnya dipakai. Pengujian di sini memastikan mekanisme itu benar-benar
memaksa, bukan hanya tersedia: keterbatasan baku tersuntik sendiri, lisensi tidak dapat
dikarang, dan artefak tanpa jejak versi kode ditolak untuk terbit.
"""

from __future__ import annotations

import pytest

from newsgis import provenance as prov_module
from newsgis.provenance import UNVERSIONED, ProvenanceError, utc_now
from newsgis.sources.registry import UnconfirmedLicenseError


class TestPenyuntikanOtomatis:
    def test_keterbatasan_konsep_bencana_tersuntik_saat_init(self, make_builder) -> None:
        builder = make_builder("karhutla")
        assert builder._limitations, "keterbatasan bawaan profil bencana tidak tersuntik"

    def test_keterbatasan_sumber_tersuntik_saat_record(self, make_builder) -> None:
        builder = make_builder("karhutla")
        before = len(builder._limitations)
        builder.record_source("firms_viirs_nrt")
        after = len(builder._limitations)
        assert after > before

    def test_peringatan_titik_panas_tidak_dapat_lupa_ditulis(self, make_builder) -> None:
        """Ini inti misi edukasi. Penulis artikel tidak perlu mengingatnya,
        dan tidak bisa menghilangkannya."""
        builder = make_builder("karhutla")
        builder.record_source("firms_viirs_nrt")
        gabungan = " ".join(builder._limitations).lower()
        assert "bukan konfirmasi kebakaran" in gabungan
        assert "batas bawah" in gabungan

    def test_ambang_kesegaran_berasal_dari_profil(self, make_builder, hazards) -> None:
        builder = make_builder("gempa")
        builder.record_source("usgs_event")
        built = builder.build()
        assert (
            built["freshness_threshold_hours"]
            == hazards.get("gempa").freshness_threshold_hours
        )

    def test_keterbatasan_tidak_terduplikat(self, make_builder) -> None:
        builder = make_builder("karhutla")
        builder.add_limitation("Catatan yang cukup panjang untuk lolos ambang minimum.")
        builder.add_limitation("Catatan yang cukup panjang untuk lolos ambang minimum.")
        occurrences = builder._limitations.count(
            "Catatan yang cukup panjang untuk lolos ambang minimum."
        )
        assert occurrences == 1

    def test_spasi_berlebih_dinormalkan(self, make_builder) -> None:
        builder = make_builder("karhutla")
        builder.add_limitation("Teks   dengan\n  spasi    berlebih yang cukup panjang.")
        assert "Teks dengan spasi berlebih yang cukup panjang." in builder._limitations

    def test_keterbatasan_kosong_diabaikan(self, make_builder) -> None:
        builder = make_builder("karhutla")
        before = len(builder._limitations)
        builder.add_limitation("   ")
        assert len(builder._limitations) == before


class TestBatasanSumber:
    def test_sumber_di_luar_profil_bencana_ditolak(self, make_builder) -> None:
        """Mencatat sumber gempa pada artikel karhutla hampir selalu salah tempel."""
        builder = make_builder("karhutla")
        with pytest.raises(ProvenanceError, match="tidak terdaftar pada profil"):
            builder.record_source("usgs_shakemap")

    def test_lisensi_belum_terkonfirmasi_ditolak_untuk_terbit(self, make_builder) -> None:
        builder = make_builder("gempa", for_publication=True)
        with pytest.raises(UnconfirmedLicenseError):
            builder.record_source("adm_bps")

    def test_lisensi_belum_terkonfirmasi_boleh_untuk_eksplorasi(self, make_builder) -> None:
        builder = make_builder("gempa", for_publication=False)
        entry = builder.record_source("adm_bps")
        assert entry["license_status"] == "unconfirmed"

    def test_build_tanpa_sumber_ditolak(self, make_builder) -> None:
        builder = make_builder("karhutla")
        with pytest.raises(ProvenanceError, match="Belum ada sumber"):
            builder.build()

    def test_notebook_wajib_disebut(self, registry, hazards) -> None:
        with pytest.raises(ProvenanceError, match="notebook wajib"):
            prov_module.ProvenanceBuilder(
                notebook="",
                hazard="karhutla",
                for_publication=False,
                source_registry=registry,
                hazard_registry=hazards,
            )


class TestAtribusiKode:
    KODE = {
        "ref": "peatfr",
        "name": "peatfr: Risk for Fire on the PeatLand",
        "author": "Melly Guslaini",
        "url": "https://github.com/mellygsln/peatfr",
        "role": "Perhitungan Peat Fire Vulnerability Index dan imputasi deret waktu",
        "language": "R",
    }

    def test_kode_tanpa_lisensi_jelas_ditolak_untuk_terbit(self, make_builder) -> None:
        """Temuan nyata: DESCRIPTION peatfr menyebut MIT tetapi repo tidak punya
        berkas LICENSE. Requirement 11.2 melarang penyalinannya."""
        builder = make_builder("karhutla", for_publication=True)
        with pytest.raises(ProvenanceError, match="belum terkonfirmasi"):
            builder.record_code_reference(
                **self.KODE,
                license="MIT dinyatakan di DESCRIPTION, berkas LICENSE tidak ada",
                license_status="unconfirmed",
            )

    def test_kode_belum_jelas_boleh_untuk_eksplorasi(self, make_builder) -> None:
        builder = make_builder("karhutla", for_publication=False)
        builder.record_code_reference(
            **self.KODE,
            license="MIT dinyatakan di DESCRIPTION, berkas LICENSE tidak ada",
            license_status="unconfirmed",
        )
        builder.record_source("firms_viirs_nrt")
        built = builder.build()
        assert built["code_references"][0]["author"] == "Melly Guslaini"

    def test_kode_terpisah_dari_sumber_data(self, make_builder) -> None:
        """Rezim lisensi kode dan data berbeda, jadi tidak boleh dicampur."""
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        builder.record_code_reference(
            **self.KODE, license="MIT", license_status="confirmed"
        )
        built = builder.build()
        source_refs = {s["ref"] for s in built["sources"]}
        code_refs = {c["ref"] for c in built["code_references"]}
        assert source_refs == {"firms_viirs_nrt"}
        assert code_refs == {"peatfr"}

    def test_license_status_tidak_sah_ditolak(self, make_builder) -> None:
        builder = make_builder("karhutla", for_publication=False)
        with pytest.raises(ProvenanceError, match="license_status"):
            builder.record_code_reference(
                **self.KODE, license="MIT", license_status="barangkali"
            )

    def test_tanpa_kode_pihak_ketiga_kunci_tidak_muncul(self, make_builder) -> None:
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        assert "code_references" not in builder.build()


class TestJejakLingkungan:
    def test_mode_eksplorasi_menandai_commit_sebagai_tak_berversi(
        self, make_builder, monkeypatch
    ) -> None:
        monkeypatch.setattr(prov_module, "git_state", lambda: (None, False))
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        assert builder.build()["generated_by"]["commit"] == UNVERSIONED

    def test_terbit_tanpa_git_ditolak(self, make_builder, monkeypatch) -> None:
        monkeypatch.setattr(prov_module, "git_state", lambda: (None, False))
        builder = make_builder("karhutla", for_publication=True)
        builder.record_source("firms_viirs_nrt")
        with pytest.raises(ProvenanceError, match="Commit git tidak dapat dibaca"):
            builder.build()

    def test_terbit_dari_tree_kotor_ditolak(self, make_builder, monkeypatch) -> None:
        """Tree kotor berarti commit hash tidak menggambarkan kode yang berjalan."""
        monkeypatch.setattr(prov_module, "git_state", lambda: ("a" * 40, True))
        builder = make_builder("karhutla", for_publication=True)
        builder.record_source("firms_viirs_nrt")
        with pytest.raises(ProvenanceError, match="Working tree kotor"):
            builder.build()

    def test_eksplorasi_dari_tree_kotor_ditandai(self, make_builder, monkeypatch) -> None:
        monkeypatch.setattr(prov_module, "git_state", lambda: ("a" * 40, True))
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        assert builder.build()["generated_by"]["commit"].endswith("-dirty")

    def test_terbit_tanpa_berkas_lock_ditolak(
        self, make_builder, monkeypatch, tmp_path
    ) -> None:
        monkeypatch.setattr(prov_module, "git_state", lambda: ("a" * 40, False))
        monkeypatch.setattr(prov_module, "REPO_ROOT", tmp_path)
        builder = make_builder("karhutla", for_publication=True)
        builder.record_source("firms_viirs_nrt")
        with pytest.raises(ProvenanceError, match="environment.lock.yml"):
            builder.build()

    def test_terbit_dengan_lock_dan_tree_bersih_berhasil(
        self, make_builder, monkeypatch, tmp_path
    ) -> None:
        monkeypatch.setattr(prov_module, "git_state", lambda: ("abc1234def5678", False))
        monkeypatch.setattr(prov_module, "REPO_ROOT", tmp_path)
        (tmp_path / "environment.lock.yml").write_text("name: newsgis\n", encoding="utf-8")
        builder = make_builder("karhutla", for_publication=True)
        builder.record_source("firms_viirs_nrt")
        generated = builder.build()["generated_by"]
        assert generated["commit"] == "abc1234def5678"
        assert generated["environment"] == "environment.lock.yml"
        assert generated["runtime"].startswith("python ")

    def test_url_run_ci_terekam_bila_ada(self, make_builder, monkeypatch) -> None:
        monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
        monkeypatch.setenv("GITHUB_REPOSITORY", "contoh/webgis-berita")
        monkeypatch.setenv("GITHUB_RUN_ID", "123456")
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        assert (
            builder.build()["generated_by"]["run_url"]
            == "https://github.com/contoh/webgis-berita/actions/runs/123456"
        )

    def test_url_run_ci_absen_di_luar_ci(self, make_builder, monkeypatch) -> None:
        for var in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"):
            monkeypatch.delenv(var, raising=False)
        builder = make_builder("karhutla", for_publication=False)
        builder.record_source("firms_viirs_nrt")
        assert "run_url" not in builder.build()["generated_by"]


class TestCapWaktu:
    def test_utc_now_memakai_sufiks_z(self) -> None:
        stamp = utc_now()
        assert stamp.endswith("Z")
        assert "+" not in stamp

    def test_utc_now_tanpa_mikrodetik(self) -> None:
        assert "." not in utc_now()
