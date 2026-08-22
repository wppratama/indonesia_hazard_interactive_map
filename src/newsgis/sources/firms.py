"""Klien NASA FIRMS untuk titik panas VIIRS.

Bentuk API (terverifikasi dari https://firms.modaps.eosdis.nasa.gov/api/area/)::

    /api/area/csv/[MAP_KEY]/[SOURCE]/[west,south,east,north]/[DAY_RANGE]
    /api/area/csv/[MAP_KEY]/[SOURCE]/[west,south,east,north]/[DAY_RANGE]/[DATE]

Dua kendala API yang membentuk desain modul ini:

1. **DAY_RANGE maksimal 5 hari.** Rentang yang lebih panjang harus dipecah menjadi
   beberapa jendela, lalu hasilnya digabung. Jendela terakhir bisa melewati tanggal
   akhir yang diminta, jadi hasilnya disaring ulang.
2. **MAP_KEY berada di dalam URL.** Provenance diterbitkan ke publik, jadi endpoint
   yang dicatat WAJIB disunting. Mencatat URL apa adanya akan membocorkan kunci API
   ke setiap artikel.

Liputan VIIRS berasal dari beberapa satelit yang lintasannya berbeda. Satu satelit
saja berarti sebagian titik panas tidak terlihat, jadi baku modul ini menanyakan
Suomi-NPP dan NOAA-20, lalu menggabungkannya.
"""

from __future__ import annotations

import csv
import io
import os
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Iterator, Sequence

BASE_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
MAP_KEY_ENV = "FIRMS_MAP_KEY"
REDACTED = "MAP_KEY"

# Batas keras dari API. Bukan pilihan desain.
MAX_DAY_RANGE = 5

# Suomi-NPP dan NOAA-20 sudah lama operasional. NOAA-21 dapat ditambahkan lewat
# argumen untuk liputan lebih rapat, tetapi tidak dijadikan baku supaya perilaku
# baku tidak bergantung pada produk yang lebih baru.
DEFAULT_SOURCES: tuple[str, ...] = ("VIIRS_SNPP_NRT", "VIIRS_NOAA20_NRT")

VALID_SOURCES = frozenset(
    {
        "VIIRS_SNPP_NRT",
        "VIIRS_SNPP_SP",
        "VIIRS_NOAA20_NRT",
        "VIIRS_NOAA20_SP",
        "VIIRS_NOAA21_NRT",
        "MODIS_NRT",
        "MODIS_SP",
        "LANDSAT_NRT",
    }
)

HOW_TO_GET_KEY = (
    "Minta MAP_KEY gratis di https://firms.modaps.eosdis.nasa.gov/api/map_key/ "
    "dengan alamat surel. Kunci dikirim lewat surel dan tidak berbiaya. "
    f"Simpan sebagai variabel lingkungan {MAP_KEY_ENV}, jangan pernah di dalam kode."
)

# Kolom numerik pada CSV VIIRS. Sisanya dibiarkan sebagai teks.
FLOAT_FIELDS = ("bright_ti4", "bright_ti5", "frp", "scan", "track")

CONFIDENCE_LABELS = {"l": "rendah", "n": "nominal", "h": "tinggi"}

RETRY_STATUS = frozenset({429, 500, 502, 503, 504})
DEFAULT_TIMEOUT = 60
DEFAULT_MAX_ATTEMPTS = 4
DEFAULT_BACKOFF = 2.0


class FirmsError(Exception):
    """Pengambilan data FIRMS gagal."""


class FirmsCredentialError(FirmsError):
    """MAP_KEY tidak tersedia."""


@dataclass(frozen=True)
class FirmsFetch:
    """Hasil pengambilan: muatan data dan metadata untuk provenance.

    Klien sumber tidak melakukan analisis dan tidak menulis artefak. Ia hanya
    mengembalikan data plus fakta pengambilan, supaya `ProvenanceBuilder` dapat
    mencatatnya tanpa mengarang apa pun.
    """

    geojson: dict[str, Any]
    record_count: int
    retrieved_at: str
    endpoint: str
    sources_queried: tuple[str, ...]
    requests_made: int
    date_start: str
    date_end: str
    empty_windows: int = 0

    @property
    def provenance_extra(self) -> dict[str, Any]:
        """Metadata khas FIRMS untuk `provenance_entry(extra=...)`."""
        return {
            "record_count": self.record_count,
            "firms_sources": list(self.sources_queried),
            "firms_requests": self.requests_made,
            "query_period": {"start": self.date_start, "end": self.date_end},
        }


def redact(url: str, map_key: str) -> str:
    """Buang MAP_KEY dari URL sebelum dicatat atau dilaporkan.

    Dipakai untuk provenance DAN untuk pesan galat, karena jejak galat sering
    ikut tersalin ke log CI publik.
    """
    if not map_key:
        return url
    return url.replace(map_key, REDACTED)


def resolve_map_key(map_key: str | None = None) -> str:
    key = map_key or os.environ.get(MAP_KEY_ENV, "")
    key = key.strip()
    if not key:
        raise FirmsCredentialError(
            f"{MAP_KEY_ENV} tidak ditemukan di variabel lingkungan. {HOW_TO_GET_KEY}"
        )
    return key


def _windows(start: date, end: date) -> Iterator[tuple[date, int]]:
    """Pecah rentang tanggal menjadi jendela maksimal MAX_DAY_RANGE hari."""
    if start > end:
        raise FirmsError(f"Tanggal mulai {start} melewati tanggal akhir {end}.")
    cursor = start
    while cursor <= end:
        remaining = (end - cursor).days + 1
        span = min(remaining, MAX_DAY_RANGE)
        yield cursor, span
        cursor += timedelta(days=span)


def _looks_like_csv_header(text: str) -> bool:
    first_line = text.splitlines()[0].lower() if text.strip() else ""
    return "latitude" in first_line and "longitude" in first_line


def _acquisition_iso(acq_date: str, acq_time: str) -> str | None:
    """Gabungkan acq_date dan acq_time menjadi cap waktu ISO.

    acq_time datang sebagai HHMM tanpa nol di depan, misalnya '512' untuk 05:12.
    """
    if not acq_date:
        return None
    padded = str(acq_time or "0").zfill(4)
    hour, minute = padded[:2], padded[2:]
    return f"{acq_date}T{hour}:{minute}:00Z"


def _to_feature(row: dict[str, str], source: str) -> dict[str, Any] | None:
    try:
        lon = float(row["longitude"])
        lat = float(row["latitude"])
    except (KeyError, TypeError, ValueError):
        return None

    properties: dict[str, Any] = {
        "firms_source": source,
        "acquired_at": _acquisition_iso(row.get("acq_date", ""), row.get("acq_time", "")),
    }

    for name in FLOAT_FIELDS:
        raw = row.get(name)
        if raw not in (None, ""):
            try:
                properties[name] = float(raw)
            except ValueError:
                pass

    for name in ("satellite", "instrument", "version", "daynight"):
        if row.get(name):
            properties[name] = row[name]

    confidence = (row.get("confidence") or "").strip()
    if confidence:
        properties["confidence"] = confidence
        # VIIRS memakai kode l/n/h. Labelnya disertakan supaya popup di peta tidak
        # perlu menerjemahkan kode sendiri.
        properties["confidence_label"] = CONFIDENCE_LABELS.get(
            confidence.lower(), confidence
        )

    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": properties,
    }


def _parse_csv(text: str, source: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    features = []
    for row in reader:
        feature = _to_feature(row, source)
        if feature is not None:
            features.append(feature)
    return features


def _get(
    url: str,
    *,
    map_key: str,
    session: Any,
    timeout: int,
    max_attempts: int,
    backoff: float,
    sleep: Any = time.sleep,
) -> str:
    """GET dengan percobaan ulang berjeda bertambah.

    Yang diulang hanya kegagalan sementara. Galat 4xx selain 429 berarti permintaan
    memang salah, dan mengulanginya hanya menghabiskan kuota transaksi.
    """
    import requests

    last_error: str = ""
    for attempt in range(1, max_attempts + 1):
        try:
            response = session.get(url, timeout=timeout)
        except requests.RequestException as exc:
            last_error = f"galat jaringan: {exc}"
        else:
            if response.status_code == 200:
                text = response.text
                if not _looks_like_csv_header(text):
                    # FIRMS kadang mengembalikan pesan galat dengan status 200,
                    # misalnya saat MAP_KEY tidak sah atau kuota habis.
                    snippet = redact(text.strip()[:300], map_key)
                    raise FirmsError(
                        "FIRMS membalas 200 tetapi isinya bukan CSV titik panas. "
                        f"Balasan: {snippet}\n"
                        "Penyebab lazim: MAP_KEY tidak sah, kuota transaksi habis, "
                        "atau kombinasi sumber dan tanggal tidak tersedia."
                    )
                return text

            if response.status_code not in RETRY_STATUS:
                raise FirmsError(
                    f"FIRMS menolak permintaan dengan status {response.status_code}: "
                    f"{redact(url, map_key)}"
                )
            last_error = f"status {response.status_code}"

        if attempt < max_attempts:
            sleep(backoff ** (attempt - 1))

    raise FirmsError(
        f"Gagal mengambil {redact(url, map_key)} setelah {max_attempts} percobaan. "
        f"Galat terakhir: {last_error}"
    )


def fetch_hotspots(
    bbox: Sequence[float],
    start: str | date,
    end: str | date,
    *,
    sources: Sequence[str] = DEFAULT_SOURCES,
    map_key: str | None = None,
    session: Any = None,
    timeout: int = DEFAULT_TIMEOUT,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    backoff: float = DEFAULT_BACKOFF,
    sleep: Any = time.sleep,
    retrieved_at: str | None = None,
) -> FirmsFetch:
    """Ambil titik panas VIIRS untuk sebuah bbox dan rentang tanggal.

    `bbox` memakai urutan [barat, selatan, timur, utara], sama dengan urutan yang
    diminta FIRMS dan yang dipakai kontrak artefak.

    Gagal keras bila ada satu jendela yang tidak dapat diambil. Mengembalikan data
    sebagian akan menghasilkan artikel yang menyebut jumlah titik panas lebih rendah
    dari kenyataan tanpa ada yang tahu.
    """
    if len(bbox) != 4:
        raise FirmsError("bbox harus [barat, selatan, timur, utara].")
    west, south, east, north = (float(v) for v in bbox)
    if west >= east or south >= north:
        raise FirmsError(
            f"bbox tidak wajar: [{west}, {south}, {east}, {north}]. "
            "Urutannya [barat, selatan, timur, utara]."
        )

    unknown = [s for s in sources if s not in VALID_SOURCES]
    if unknown:
        raise FirmsError(
            f"Sumber FIRMS tidak dikenal: {', '.join(unknown)}. "
            f"Yang sah: {', '.join(sorted(VALID_SOURCES))}"
        )
    if not sources:
        raise FirmsError("Minimal satu sumber FIRMS harus disebut.")

    start_date = date.fromisoformat(start) if isinstance(start, str) else start
    end_date = date.fromisoformat(end) if isinstance(end, str) else end

    key = resolve_map_key(map_key)
    area = f"{west},{south},{east},{north}"

    owns_session = session is None
    if owns_session:
        import requests

        session = requests.Session()

    features: list[dict[str, Any]] = []
    requests_made = 0
    empty_windows = 0

    try:
        for source in sources:
            for window_start, span in _windows(start_date, end_date):
                url = f"{BASE_URL}/{key}/{source}/{area}/{span}/{window_start.isoformat()}"
                text = _get(
                    url,
                    map_key=key,
                    session=session,
                    timeout=timeout,
                    max_attempts=max_attempts,
                    backoff=backoff,
                    sleep=sleep,
                )
                requests_made += 1
                window_features = _parse_csv(text, source)
                if not window_features:
                    empty_windows += 1
                features.extend(window_features)
    finally:
        if owns_session:
            session.close()

    # Jendela terakhir dapat melewati tanggal akhir yang diminta, karena DAY_RANGE
    # bekerja dalam blok. Saring supaya artikel tidak memuat hari di luar periode.
    start_iso, end_iso = start_date.isoformat(), end_date.isoformat()
    filtered = [
        feature
        for feature in features
        if (acquired := feature["properties"].get("acquired_at")) is None
        or start_iso <= acquired[:10] <= end_iso
    ]

    filtered.sort(
        key=lambda f: (
            f["properties"].get("acquired_at") or "",
            f["properties"]["firms_source"],
        )
    )

    from ..provenance import utc_now

    return FirmsFetch(
        geojson={"type": "FeatureCollection", "features": filtered},
        record_count=len(filtered),
        retrieved_at=retrieved_at or utc_now(),
        endpoint=f"{BASE_URL}/{REDACTED}/{'|'.join(sources)}/{area}/<=5/{start_iso}..{end_iso}",
        sources_queried=tuple(sources),
        requests_made=requests_made,
        date_start=start_iso,
        date_end=end_iso,
        empty_windows=empty_windows,
    )
