"""Hasilkan artefak SINTETIS untuk pengembangan lapis sajian.

Tujuannya membangun dan menguji peta tanpa menunggu FIRMS_MAP_KEY dan tanpa memakai
kuota API. Datanya karangan.

Keluarannya masuk ke `web/dev-data/`, yang di-gitignore, dan BUKAN ke `public/data/`.
Alasannya tegas: data sintetis di direktori terbit bisa tersalin ke situs produksi dan
dikira nyata. Direktori terbit hanya untuk artefak dari notebook sungguhan.

Jalankan:

    python tools/make_dev_artifact.py

lalu bangun situs dengan menunjuk direktori itu:

    cd web
    $env:ARTIFACT_DIR = "../web/dev-data"
    npm run build

Artefak ini juga berfungsi sebagai uji nyata klaim multi-bencana: dua artikel, dua
jenis bencana, dan keempat jenis geometri, tanpa satu pun komponen khusus bencana.
"""

from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from newsgis.artifacts import VectorLayer, write_dataset  # noqa: E402
from newsgis.provenance import ProvenanceBuilder  # noqa: E402

OUT_DIR = REPO_ROOT / "web" / "dev-data"

SYNTHETIC_WARNING = (
    "ARTEFAK SINTETIS UNTUK PENGEMBANGAN. Angka dan geometri pada artikel ini "
    "dikarang, bukan berasal dari pengamatan mana pun, dan tidak boleh dikutip."
)


def hotspot_features() -> dict:
    """Titik panas karangan yang tersebar di Kalimantan Barat."""
    features = []
    for index in range(180):
        angle = index * 2.399
        radius = 0.9 * math.sqrt(index / 180)
        lon = 110.6 + radius * math.cos(angle) * 2.4
        lat = -0.7 + radius * math.sin(angle) * 1.6
        day = 15 + (index % 7)
        hour = 3 + (index % 9)
        frp = round(4.0 + (index % 23) * 3.7, 1)
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(lon, 6), round(lat, 6)],
                },
                "properties": {
                    "firms_source": "VIIRS_SNPP_NRT" if index % 2 else "VIIRS_NOAA20_NRT",
                    "acquired_at": f"2026-08-{day:02d}T{hour:02d}:{index % 60:02d}:00Z",
                    "frp": frp,
                    "bright_ti4": round(300.0 + (index % 40) * 1.5, 1),
                    "confidence": ["l", "n", "h"][index % 3],
                    "confidence_label": ["rendah", "nominal", "tinggi"][index % 3],
                    "daynight": "D",
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def kabupaten_features() -> dict:
    """Poligon kabupaten karangan dengan atribut paparan penduduk per kelas MMI."""
    names = [
        ("Sikka", 6, 148_000),
        ("Ende", 6, 121_000),
        ("Nagekeo", 5, 74_000),
        ("Ngada", 5, 58_000),
        ("Flores Timur", 4, 39_000),
        ("Manggarai", 4, 27_000),
    ]
    features = []
    for index, (nama, mmi, penduduk) in enumerate(names):
        cx = 121.0 + (index % 3) * 0.85
        cy = -8.5 - (index // 3) * 0.7
        ring = []
        for step in range(9):
            angle = step / 8 * 2 * math.pi
            ring.append(
                [
                    round(cx + 0.38 * math.cos(angle), 6),
                    round(cy + 0.28 * math.sin(angle), 6),
                ]
            )
        ring.append(ring[0])
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {
                    "nama": nama,
                    "mmi_maks": mmi,
                    "penduduk_terpapar": penduduk,
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def epicentre_features() -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [121.62, -8.42]},
                "properties": {
                    "magnitudo_bmkg": 6.4,
                    "magnitudo_usgs": 6.2,
                    "kedalaman_km": 24,
                    "waktu": "2026-08-19T14:11:00Z",
                },
            }
        ],
    }


def mmi_contour_features() -> dict:
    """Kontur intensitas guncangan karangan."""
    features = []
    for mmi, radius in ((6, 0.95), (5, 1.65), (4, 2.5)):
        ring = []
        for step in range(41):
            angle = step / 40 * 2 * math.pi
            ring.append(
                [
                    round(121.62 + radius * math.cos(angle) * 1.15, 6),
                    round(-8.42 + radius * math.sin(angle) * 0.8, 6),
                ]
            )
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": ring},
                "properties": {"mmi": mmi},
            }
        )
    return {"type": "FeatureCollection", "features": features}


def build_karhutla() -> Path:
    prov = ProvenanceBuilder(
        notebook="tools/make_dev_artifact.py",
        hazard="karhutla",
        for_publication=False,
    )
    prov.record_source("firms_viirs_nrt", record_count=180)
    prov.add_limitation(SYNTHETIC_WARNING)

    layer = VectorLayer(
        id="hotspot",
        title="Titik panas VIIRS",
        kind="point",
        evidence_type="observation",
        source_ref="firms_viirs_nrt",
        reader_note=(
            "Setiap titik adalah piksel 375 m yang terdeteksi lebih panas dari "
            "sekitarnya. Ini deteksi anomali termal, bukan konfirmasi kebakaran hutan."
        ),
        geojson=hotspot_features(),
        style={"palette": "inferno", "field": "frp", "unit": "MW"},
    )

    return write_dataset(
        article={
            "slug": "contoh-karhutla-kalbar",
            "version": 1,
            "title": "CONTOH SINTETIS: Titik Panas di Kalimantan Barat",
            "hazard": "karhutla",
            "region": {"adm1": "Kalimantan Barat", "bbox": [108.8, -3.1, 114.3, 1.7]},
            "event_period": {"start": "2026-08-15", "end": "2026-08-21"},
        },
        layers=[layer],
        provenance=prov,
        base_dir=OUT_DIR,
    )


def build_gempa() -> Path:
    """Artikel gempa. Menguji polygon, line, dan point sekaligus.

    Kalau artikel ini butuh komponen peta baru, klaim multi-bencana gagal dan yang
    diperbaiki adalah kontrak artefak, bukan lapis sajian.
    """
    prov = ProvenanceBuilder(
        notebook="tools/make_dev_artifact.py",
        hazard="gempa",
        for_publication=False,
    )
    prov.record_source("usgs_event", record_count=1)
    prov.record_source("usgs_shakemap", record_count=3, extra={"shakemap_version": 5})
    prov.record_source("worldpop", record_count=6)
    prov.add_limitation(SYNTHETIC_WARNING)
    prov.add_limitation(
        "Layer paparan penduduk sebenarnya berasal dari tiga sumber sekaligus: grid "
        "intensitas ShakeMap, raster populasi WorldPop, dan batas administratif. "
        "Kontrak artefak saat ini hanya mencatat satu source_ref per layer, sehingga "
        "kaitan lengkapnya dijelaskan di sini."
    )

    exposure = VectorLayer(
        id="paparan_penduduk",
        title="Penduduk terpapar guncangan menurut kabupaten",
        kind="polygon",
        evidence_type="derived",
        source_ref="worldpop",
        reader_note=(
            "Penduduk terpapar bukan penduduk terdampak. Angka ini menghitung berapa "
            "orang tinggal di area dengan intensitas guncangan tertentu, bukan berapa "
            "yang mengalami kerusakan."
        ),
        geojson=kabupaten_features(),
        style={
            "palette": "magma",
            "field": "penduduk_terpapar",
            "unit": "orang",
            "classes": [25000, 50000, 80000, 120000, 160000],
        },
    )

    contour = VectorLayer(
        id="kontur_mmi",
        title="Kontur intensitas guncangan (MMI)",
        kind="line",
        evidence_type="model",
        source_ref="usgs_shakemap",
        reader_note=(
            "Intensitas guncangan bukan kerusakan. Kerusakan bergantung pada kualitas "
            "bangunan, jenis tanah, dan kepadatan hunian."
        ),
        geojson=mmi_contour_features(),
        style={"field": "mmi", "unit": "MMI"},
        model={
            "name": "USGS ShakeMap",
            "institution": "United States Geological Survey",
            "tier": "institutional_operational",
            "resolution": "grid interpolasi sekitar 1 km",
            "initialised_at": "2026-08-19T15:02:00Z",
        },
    )

    epicentre = VectorLayer(
        id="episentrum",
        title="Episentrum",
        kind="point",
        evidence_type="observation",
        source_ref="usgs_event",
        reader_note=(
            "Episentrum adalah titik di permukaan tepat di atas sumber gempa, bukan "
            "lokasi kerusakan terparah. Magnitudo BMKG dan USGS dapat berbeda."
        ),
        geojson=epicentre_features(),
        style={"field": "magnitudo_bmkg", "unit": "M"},
    )

    return write_dataset(
        article={
            "slug": "contoh-gempa-ntt",
            "version": 1,
            "title": "CONTOH SINTETIS: Wilayah Terdampak Gempa Nusa Tenggara Timur",
            "hazard": "gempa",
            "region": {"adm1": "Nusa Tenggara Timur", "bbox": [118.9, -11.0, 125.2, -8.0]},
            "event_period": {"start": "2026-08-19", "end": "2026-08-21"},
            "event_id": "contoh0000abcd",
        },
        layers=[exposure, contour, epicentre],
        provenance=prov,
        base_dir=OUT_DIR,
    )


def main() -> int:
    shutil.rmtree(OUT_DIR, ignore_errors=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    for builder in (build_karhutla, build_gempa):
        target = builder()
        files = sorted(p.name for p in target.rglob("*") if p.is_file())
        print(f"{target.relative_to(REPO_ROOT)}")
        for name in files:
            print(f"    {name}")

    print(f"\nArtefak sintetis siap di {OUT_DIR.relative_to(REPO_ROOT)}")
    print("Bangun situs dengan ARTIFACT_DIR menunjuk direktori itu.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
