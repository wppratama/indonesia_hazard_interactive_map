"""Pengujian klien NASA FIRMS.

Seluruh pengujian memakai HTTP palsu. Tidak ada panggilan jaringan, tidak ada
MAP_KEY sungguhan, dan tidak ada kuota transaksi yang terpakai. Pengujian yang
bergantung pada jaringan akan gagal acak di CI dan menghabiskan kuota gratis.

Yang paling penting diuji di sini adalah dua hal yang mudah salah dan berakibat
serius: pemecahan jendela 5 hari (kalau salah, jumlah titik panas jadi keliru) dan
penyuntingan MAP_KEY (kalau lupa, kunci API bocor ke setiap artikel terbit).
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from newsgis.sources import firms
from newsgis.sources.firms import (
    MAP_KEY_ENV,
    REDACTED,
    FirmsCredentialError,
    FirmsError,
    fetch_hotspots,
    redact,
)

BBOX = [108.8, -3.1, 114.3, 1.7]
FAKE_KEY = "abcdef0123456789abcdef0123456789"

CSV_HEADER = (
    "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,"
    "instrument,confidence,version,bright_ti5,frp,daynight"
)


def csv_rows(*rows: str) -> str:
    return "\n".join([CSV_HEADER, *rows]) + "\n"


ROW_A = "-0.0512,109.3312,320.5,0.4,0.36,2026-08-15,512,N,VIIRS,n,2.0NRT,295.1,12.4,D"
ROW_B = "-0.7788,110.1188,340.2,0.5,0.45,2026-08-18,1423,N,VIIRS,h,2.0NRT,301.7,31.9,D"


class FakeResponse:
    def __init__(self, status_code: int = 200, text: str = "") -> None:
        self.status_code = status_code
        self.text = text


class FakeSession:
    """Sesi HTTP palsu yang merekam URL yang diminta."""

    def __init__(self, responses: list[Any] | None = None, default: Any = None) -> None:
        self.responses = list(responses or [])
        self.default = default if default is not None else FakeResponse(200, csv_rows())
        self.urls: list[str] = []
        self.closed = False

    def get(self, url: str, timeout: int | None = None) -> Any:
        self.urls.append(url)
        if self.responses:
            item = self.responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return self.default

    def close(self) -> None:
        self.closed = True


def no_sleep(_seconds: float) -> None:
    """Hilangkan jeda supaya pengujian percobaan ulang tetap cepat."""


class TestKredensial:
    def test_map_key_hilang_ditolak_dengan_petunjuk(self, monkeypatch) -> None:
        monkeypatch.delenv(MAP_KEY_ENV, raising=False)
        with pytest.raises(FirmsCredentialError, match="firms.modaps.eosdis.nasa.gov"):
            fetch_hotspots(BBOX, "2026-08-15", "2026-08-16", session=FakeSession())

    def test_map_key_kosong_ditolak(self, monkeypatch) -> None:
        monkeypatch.setenv(MAP_KEY_ENV, "   ")
        with pytest.raises(FirmsCredentialError):
            fetch_hotspots(BBOX, "2026-08-15", "2026-08-16", session=FakeSession())

    def test_map_key_dibaca_dari_lingkungan(self, monkeypatch) -> None:
        monkeypatch.setenv(MAP_KEY_ENV, FAKE_KEY)
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-16",
            sources=("VIIRS_SNPP_NRT",),
            session=session,
            sleep=no_sleep,
        )
        assert result.record_count == 1
        assert FAKE_KEY in session.urls[0]

    def test_baku_menanyakan_dua_satelit(self, monkeypatch) -> None:
        """Liputan VIIRS berasal dari beberapa satelit dengan lintasan berbeda.
        Satu satelit saja berarti sebagian titik panas tidak terlihat."""
        monkeypatch.setenv(MAP_KEY_ENV, FAKE_KEY)
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A)))
        result = fetch_hotspots(
            BBOX, "2026-08-15", "2026-08-16", session=session, sleep=no_sleep
        )
        assert result.sources_queried == ("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT")
        assert result.requests_made == 2

    def test_argumen_menang_atas_lingkungan(self, monkeypatch) -> None:
        monkeypatch.setenv(MAP_KEY_ENV, "kunci-lingkungan")
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert FAKE_KEY in session.urls[0]


class TestPenyuntinganKunci:
    def test_redact_membuang_kunci(self) -> None:
        url = f"https://contoh.test/api/{FAKE_KEY}/VIIRS/1"
        assert FAKE_KEY not in redact(url, FAKE_KEY)
        assert REDACTED in redact(url, FAKE_KEY)

    def test_endpoint_provenance_tidak_memuat_kunci(self) -> None:
        """Provenance diterbitkan ke publik. Ini pengujian kebocoran kredensial."""
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-16",
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert FAKE_KEY not in result.endpoint
        assert REDACTED in result.endpoint

    def test_pesan_galat_tidak_membocorkan_kunci(self) -> None:
        """Jejak galat sering tersalin ke log CI publik."""
        session = FakeSession(default=FakeResponse(404, ""))
        with pytest.raises(FirmsError) as exc:
            fetch_hotspots(
                BBOX,
                "2026-08-15",
                "2026-08-15",
                map_key=FAKE_KEY,
                session=session,
                sleep=no_sleep,
            )
        assert FAKE_KEY not in str(exc.value)

    def test_balasan_galat_tidak_membocorkan_kunci(self) -> None:
        body = f"Invalid MAP_KEY {FAKE_KEY} supplied"
        session = FakeSession(default=FakeResponse(200, body))
        with pytest.raises(FirmsError) as exc:
            fetch_hotspots(
                BBOX,
                "2026-08-15",
                "2026-08-15",
                map_key=FAKE_KEY,
                session=session,
                sleep=no_sleep,
            )
        assert FAKE_KEY not in str(exc.value)


class TestPemecahanJendela:
    def test_rentang_pendek_satu_permintaan_per_sumber(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-17",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert len(session.urls) == 1
        assert session.urls[0].endswith("/3/2026-08-15")

    def test_rentang_panjang_dipecah_maksimal_lima_hari(self) -> None:
        """15 sampai 26 Agustus adalah 12 hari, jadi 5 + 5 + 2."""
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-26",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert len(session.urls) == 3
        assert session.urls[0].endswith("/5/2026-08-15")
        assert session.urls[1].endswith("/5/2026-08-20")
        assert session.urls[2].endswith("/2/2026-08-25")

    def test_setiap_sumber_ditanya_terpisah(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-24",
            sources=("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT"),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        # 10 hari = 2 jendela, dikali 2 satelit.
        assert len(session.urls) == 4
        assert result.requests_made == 4
        assert "VIIRS_SNPP_NRT" in session.urls[0]
        assert "VIIRS_NOAA20_NRT" in session.urls[2]

    def test_satu_hari_menghasilkan_day_range_satu(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert session.urls[0].endswith("/1/2026-08-15")

    def test_jendela_membagi_rentang_tanpa_celah(self) -> None:
        windows = list(firms._windows(date(2026, 8, 15), date(2026, 8, 26)))
        covered: list[date] = []
        for start, span in windows:
            covered.extend(start + firms.timedelta(days=i) for i in range(span))
        # Jendela terakhir tidak boleh melewati akhir rentang.
        assert covered[0] == date(2026, 8, 15)
        assert covered[-1] == date(2026, 8, 26)
        assert len(covered) == len(set(covered)) == 12


class TestPenguraianCsv:
    def test_baris_menjadi_fitur_geojson(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert result.geojson["type"] == "FeatureCollection"
        feature = result.geojson["features"][0]
        assert feature["geometry"]["coordinates"] == [109.3312, -0.0512]
        assert feature["properties"]["frp"] == 12.4
        assert feature["properties"]["firms_source"] == "VIIRS_SNPP_NRT"

    def test_waktu_akuisisi_dinormalkan(self) -> None:
        """acq_time datang sebagai HHMM tanpa nol di depan: '512' berarti 05:12."""
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert result.geojson["features"][0]["properties"]["acquired_at"] == (
            "2026-08-15T05:12:00Z"
        )

    def test_kode_keyakinan_diberi_label(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A, ROW_B)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-19",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        labels = {
            f["properties"]["confidence"]: f["properties"]["confidence_label"]
            for f in result.geojson["features"]
        }
        assert labels == {"n": "nominal", "h": "tinggi"}

    def test_csv_kosong_menghasilkan_nol_fitur(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert result.record_count == 0
        assert result.empty_windows == 1

    def test_baris_tanpa_koordinat_dilewati(self) -> None:
        rusak = ",,320.5,0.4,0.36,2026-08-15,512,N,VIIRS,n,2.0NRT,295.1,12.4,D"
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A, rusak)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert result.record_count == 1

    def test_fitur_di_luar_periode_disaring(self) -> None:
        """Jendela 5 hari bekerja dalam blok, jadi hasilnya bisa melewati akhir
        periode yang diminta. Artikel tidak boleh memuat hari di luar periode."""
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A, ROW_B)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-16",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        # ROW_B tanggal 18 Agustus, di luar periode 15 sampai 16.
        assert result.record_count == 1
        assert result.geojson["features"][0]["properties"]["acquired_at"].startswith(
            "2026-08-15"
        )

    def test_fitur_terurut_menurut_waktu(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_B, ROW_A)))
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-19",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        stamps = [f["properties"]["acquired_at"] for f in result.geojson["features"]]
        assert stamps == sorted(stamps)


class TestPercobaanUlang:
    def test_status_sementara_dicoba_ulang(self) -> None:
        session = FakeSession(
            responses=[
                FakeResponse(503, ""),
                FakeResponse(429, ""),
                FakeResponse(200, csv_rows(ROW_A)),
            ]
        )
        result = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert result.record_count == 1
        assert len(session.urls) == 3

    def test_galat_permanen_tidak_dicoba_ulang(self) -> None:
        """404 berarti permintaannya memang salah. Mengulang hanya
        menghabiskan kuota transaksi gratis."""
        session = FakeSession(default=FakeResponse(404, ""))
        with pytest.raises(FirmsError, match="status 404"):
            fetch_hotspots(
                BBOX,
                "2026-08-15",
                "2026-08-15",
                sources=("VIIRS_SNPP_NRT",),
                map_key=FAKE_KEY,
                session=session,
                sleep=no_sleep,
            )
        assert len(session.urls) == 1

    def test_menyerah_setelah_batas_percobaan(self) -> None:
        session = FakeSession(default=FakeResponse(503, ""))
        with pytest.raises(FirmsError, match="setelah 4 percobaan"):
            fetch_hotspots(
                BBOX,
                "2026-08-15",
                "2026-08-15",
                sources=("VIIRS_SNPP_NRT",),
                map_key=FAKE_KEY,
                session=session,
                sleep=no_sleep,
            )
        assert len(session.urls) == 4

    def test_jeda_bertambah(self) -> None:
        jeda: list[float] = []
        session = FakeSession(
            responses=[FakeResponse(503, ""), FakeResponse(503, ""), FakeResponse(200, csv_rows())]
        )
        fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=jeda.append,
            backoff=2.0,
        )
        assert jeda == [1.0, 2.0]

    def test_gagal_keras_tanpa_data_sebagian(self) -> None:
        """Mengembalikan data sebagian akan menghasilkan artikel yang menyebut
        jumlah titik panas lebih rendah dari kenyataan tanpa ada yang tahu."""
        session = FakeSession(
            responses=[FakeResponse(200, csv_rows(ROW_A))] + [FakeResponse(500, "")] * 4
        )
        with pytest.raises(FirmsError):
            fetch_hotspots(
                BBOX,
                "2026-08-15",
                "2026-08-24",
                sources=("VIIRS_SNPP_NRT",),
                map_key=FAKE_KEY,
                session=session,
                sleep=no_sleep,
            )


class TestValidasiArgumen:
    def test_bbox_salah_panjang_ditolak(self) -> None:
        with pytest.raises(FirmsError, match="bbox"):
            fetch_hotspots([1, 2, 3], "2026-08-15", "2026-08-15", map_key=FAKE_KEY)

    def test_bbox_terbalik_ditolak(self) -> None:
        with pytest.raises(FirmsError, match="tidak wajar"):
            fetch_hotspots(
                [114.3, -3.1, 108.8, 1.7], "2026-08-15", "2026-08-15", map_key=FAKE_KEY
            )

    def test_sumber_tidak_dikenal_ditolak(self) -> None:
        with pytest.raises(FirmsError, match="tidak dikenal"):
            fetch_hotspots(
                BBOX,
                "2026-08-15",
                "2026-08-15",
                sources=("VIIRS_SENTINEL",),
                map_key=FAKE_KEY,
            )

    def test_tanpa_sumber_ditolak(self) -> None:
        with pytest.raises(FirmsError, match="Minimal satu sumber"):
            fetch_hotspots(BBOX, "2026-08-15", "2026-08-15", sources=(), map_key=FAKE_KEY)

    def test_tanggal_terbalik_ditolak(self) -> None:
        with pytest.raises(FirmsError, match="melewati tanggal akhir"):
            fetch_hotspots(
                BBOX,
                "2026-08-20",
                "2026-08-15",
                sources=("VIIRS_SNPP_NRT",),
                map_key=FAKE_KEY,
                session=FakeSession(),
                sleep=no_sleep,
            )

    def test_objek_date_diterima(self) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        result = fetch_hotspots(
            BBOX,
            date(2026, 8, 15),
            date(2026, 8, 16),
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert result.date_start == "2026-08-15"
        assert result.date_end == "2026-08-16"


class TestIntegrasiProvenance:
    def test_metadata_siap_dipakai_provenance_builder(self, make_builder) -> None:
        session = FakeSession(default=FakeResponse(200, csv_rows(ROW_A)))
        fetched = fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-16",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )

        builder = make_builder("karhutla", for_publication=False)
        entry = builder.record_source(
            "firms_viirs_nrt",
            retrieved_at=fetched.retrieved_at,
            endpoint=fetched.endpoint,
            extra=fetched.provenance_extra,
        )

        assert entry["record_count"] == 1
        assert entry["firms_sources"] == ["VIIRS_SNPP_NRT"]
        assert entry["firms_requests"] == 1
        assert FAKE_KEY not in entry["endpoint"]
        # Metadata statis tetap berasal dari registri, bukan dari klien.
        assert entry["spatial_resolution"] == "375 m"

    def test_sesi_milik_sendiri_ditutup(self) -> None:
        """Sesi yang dibuat penelepon TIDAK ditutup klien."""
        session = FakeSession(default=FakeResponse(200, csv_rows()))
        fetch_hotspots(
            BBOX,
            "2026-08-15",
            "2026-08-15",
            sources=("VIIRS_SNPP_NRT",),
            map_key=FAKE_KEY,
            session=session,
            sleep=no_sleep,
        )
        assert not session.closed
