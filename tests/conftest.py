"""Fixture bersama untuk pengujian kontrak artefak.

Sebagian besar pengujian berjalan dalam mode eksplorasi (`for_publication=False`),
supaya tidak bergantung pada keberadaan repositori git bersih maupun berkas lock.
Perilaku khusus mode terbit diuji terpisah dengan memalsukan keadaan git.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pytest

from newsgis.hazards import HazardRegistry
from newsgis.provenance import ProvenanceBuilder
from newsgis.sources.registry import SourceRegistry


@pytest.fixture(scope="session")
def registry() -> SourceRegistry:
    return SourceRegistry.load()


@pytest.fixture(scope="session")
def hazards(registry: SourceRegistry) -> HazardRegistry:
    return HazardRegistry.load(source_registry=registry)


@pytest.fixture
def make_builder(registry: SourceRegistry, hazards: HazardRegistry):
    """Pabrik ProvenanceBuilder dalam mode eksplorasi."""

    def _make(
        hazard: str = "karhutla",
        notebook: str = "notebooks/01_karhutla_kalbar.ipynb",
        for_publication: bool = False,
    ) -> ProvenanceBuilder:
        return ProvenanceBuilder(
            notebook=notebook,
            hazard=hazard,
            for_publication=for_publication,
            source_registry=registry,
            hazard_registry=hazards,
        )

    return _make


@pytest.fixture
def article() -> dict[str, Any]:
    return {
        "slug": "karhutla-kalbar-2026-08",
        "version": 1,
        "title": "Sebaran Titik Panas di Kalimantan Barat, Agustus 2026",
        "hazard": "karhutla",
        "region": {"adm1": "Kalimantan Barat", "bbox": [108.8, -3.1, 114.3, 1.7]},
        "event_period": {"start": "2026-08-15", "end": "2026-08-21"},
    }


@pytest.fixture
def point_geojson() -> dict[str, Any]:
    """Titik panas kecil, cukup untuk menguji jalur vektor."""
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [109.3312345678, -0.0512345678]},
                "properties": {"frp": 12.4, "confidence": "nominal"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [110.1187654321, -0.7787654321]},
                "properties": {"frp": 31.9, "confidence": "high"},
            },
        ],
    }


@pytest.fixture
def big_polygon_geojson() -> dict[str, Any]:
    """Poligon bergerigi yang cukup besar untuk memicu penyederhanaan."""
    features = []
    for poly_index in range(60):
        base_lon = 108.8 + poly_index * 0.05
        ring = []
        for step in range(700):
            angle = step / 700 * 2 * math.pi
            # Radius bergelombang halus supaya simplify punya sesuatu untuk dibuang.
            radius = 0.02 + 0.0015 * ((step % 7) - 3)
            ring.append(
                [
                    round(base_lon + radius * math.cos(angle), 10),
                    round(-0.5 + radius * math.sin(angle), 10),
                ]
            )
        ring.append(ring[0])
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"kode": f"KAB{poly_index:03d}", "penduduk": 1000 + poly_index},
            }
        )
    return {"type": "FeatureCollection", "features": features}


@pytest.fixture
def reader_note() -> str:
    return (
        "Setiap titik adalah piksel 375 m yang terdeteksi lebih panas dari sekitarnya, "
        "bukan konfirmasi kebakaran hutan."
    )


@pytest.fixture
def write_dataset_dir(tmp_path: Path):
    """Tulis dokumen dataset.json mentah ke struktur direktori yang benar.

    Dipakai pengujian validator untuk membuat artefak cacat secara sengaja, tanpa
    melewati penulis artefak yang justru akan menolaknya.
    """

    def _write(
        document: dict[str, Any],
        *,
        files: dict[str, str] | None = None,
        slug: str | None = None,
        version: int | None = None,
    ) -> Path:
        art = document.get("article", {})
        resolved_slug = slug or art.get("slug", "artikel")
        resolved_version = version if version is not None else art.get("version", 1)

        dataset_dir = tmp_path / str(resolved_slug) / f"v{resolved_version}"
        dataset_dir.mkdir(parents=True, exist_ok=True)
        (dataset_dir / "dataset.json").write_text(
            json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        for name, content in (files or {}).items():
            path = dataset_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        return dataset_dir

    return _write
