"""Penulis artefak.

Tiga jaminan yang ditegakkan modul ini:

1. **Atomik.** Seluruh berkas dirakit di direktori staging, divalidasi di sana, lalu
   dipindahkan dengan satu operasi rename. Pembaca tidak pernah melihat artefak
   separuh jadi, dan kegagalan di tengah jalan tidak meninggalkan sisa.
2. **Tidak menimpa.** Versi yang sudah ada ditolak. Requirement 7.1: artefak artikel
   yang sudah terbit tidak boleh ditimpa pembaruan pipeline berikutnya.
3. **Penyederhanaan tercatat.** Bila geometri disederhanakan karena melewati ambang
   ukuran, faktanya masuk ke `layer.simplified` dan ke daftar keterbatasan.
   Requirement 9.2.

Yang sengaja TIDAK dilakukan: menjatuhkan fitur secara diam-diam. Membuang titik agar
berkas mengecil akan memalsukan jumlah, dan jumlah titik panas adalah angka yang
dikutip pembaca. Kalau layer titik tetap terlalu besar, penulis gagal keras dan
meminta pemakaian format berjenjang.
"""

from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .provenance import ProvenanceBuilder, utc_now
from .schema import VECTOR_KINDS
from .validate import validate_path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_DIR = REPO_ROOT / "public" / "data"

# Ambang ukuran per berkas vektor. Di atas ini, artefak mulai terasa lambat pada
# koneksi seluler, yang dilarang Requirement 9.1.
DEFAULT_MAX_VECTOR_BYTES = 10 * 1024 * 1024

# Toleransi penyederhanaan dalam derajat, dicoba berurutan dari paling halus.
# 0,0005 derajat kira-kira 55 m di ekuator.
SIMPLIFY_TOLERANCES = (0.0005, 0.001, 0.002, 0.005, 0.01)

# 6 desimal kira-kira 11 cm di ekuator, jauh di bawah resolusi seluruh sumber data
# yang dipakai platform ini. Pembulatan sebesar ini tidak menghilangkan informasi
# yang bermakna, jadi tidak dicatat sebagai keterbatasan.
COORD_PRECISION = 6


class ArtifactError(Exception):
    """Artefak tidak dapat ditulis."""


@dataclass
class VectorLayer:
    """Layer vektor beserta muatan GeoJSON-nya."""

    id: str
    title: str
    kind: str
    evidence_type: str
    source_refs: str | list[str]
    reader_note: str
    geojson: dict[str, Any]
    style: dict[str, Any] | None = None
    model: dict[str, Any] | None = None
    filename: str | None = None

    def __post_init__(self) -> None:
        # Normalisasi: selalu simpan sebagai list.
        if isinstance(self.source_refs, str):
            object.__setattr__(self, "source_refs", [self.source_refs])
        if self.kind not in VECTOR_KINDS:
            raise ArtifactError(
                f"VectorLayer '{self.id}' punya kind '{self.kind}'. "
                f"Yang sah: {', '.join(VECTOR_KINDS)}"
            )
        if self.geojson.get("type") != "FeatureCollection":
            raise ArtifactError(
                f"Layer '{self.id}': geojson harus berupa FeatureCollection."
            )
        if self.filename is None:
            self.filename = f"{self.id}.geojson"

    @property
    def feature_count(self) -> int:
        return len(self.geojson.get("features") or [])


@dataclass
class RasterFrame:
    """Satu langkah waktu raster, menunjuk PNG yang sudah dirender di disk."""

    t: str
    source: Path

    def __post_init__(self) -> None:
        self.source = Path(self.source)
        if not self.source.is_file():
            raise ArtifactError(f"Frame '{self.t}': berkas tidak ada: {self.source}")


@dataclass
class RasterFramesLayer:
    """Layer raster deret waktu sebagai rangkaian PNG."""

    id: str
    title: str
    evidence_type: str
    source_refs: str | list[str]
    reader_note: str
    frames: Sequence[RasterFrame]
    bounds: Sequence[float]
    value_scale: dict[str, Any]
    style: dict[str, Any] | None = None
    model: dict[str, Any] | None = None
    kind: str = field(default="raster_frames", init=False)

    def __post_init__(self) -> None:
        if isinstance(self.source_refs, str):
            object.__setattr__(self, "source_refs", [self.source_refs])
        if not self.frames:
            raise ArtifactError(f"Layer '{self.id}': tidak ada frame.")


Layer = VectorLayer | RasterFramesLayer


def _round_coords(node: Any, precision: int) -> Any:
    """Bulatkan seluruh koordinat secara rekursif."""
    if isinstance(node, float):
        return round(node, precision)
    if isinstance(node, list):
        return [_round_coords(item, precision) for item in node]
    return node


def _compact_geojson(feature_collection: dict[str, Any], precision: int) -> dict[str, Any]:
    """Kembalikan salinan dengan koordinat dibulatkan."""
    compacted = json.loads(json.dumps(feature_collection))
    for feature in compacted.get("features") or []:
        geometry = feature.get("geometry")
        if isinstance(geometry, dict) and "coordinates" in geometry:
            geometry["coordinates"] = _round_coords(geometry["coordinates"], precision)
    return compacted


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _simplify(feature_collection: dict[str, Any], tolerance: float) -> dict[str, Any]:
    """Sederhanakan geometri garis dan poligon dengan toleransi tertentu.

    shapely diimpor malas supaya kontrak artefak tetap dapat ditulis dan divalidasi
    tanpa memasang seluruh tumpukan geospasial.
    """
    try:
        from shapely.geometry import mapping, shape
    except ImportError as exc:  # pragma: no cover
        raise ArtifactError(
            "Penyederhanaan geometri membutuhkan shapely. Pasang dengan: "
            "pip install 'newsgis[geo]'"
        ) from exc

    simplified = json.loads(json.dumps(feature_collection))
    for feature in simplified.get("features") or []:
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            continue
        try:
            geom = shape(geometry)
        except (ValueError, TypeError, AttributeError):
            continue
        reduced = geom.simplify(tolerance, preserve_topology=True)
        if reduced.is_empty:
            # Menjatuhkan fitur akan mengubah jumlah yang dikutip pembaca.
            # Lebih baik pertahankan geometri asli daripada memalsukan cakupan.
            continue
        feature["geometry"] = mapping(reduced)
    return simplified


def _write_vector_layer(
    layer: VectorLayer,
    dataset_dir: Path,
    *,
    max_bytes: int,
) -> tuple[dict[str, Any], str | None]:
    """Tulis satu layer vektor. Kembalikan (entri manifes, teks keterbatasan atau None)."""
    payload = _compact_geojson(layer.geojson, COORD_PRECISION)
    text = _dump(payload)
    original_bytes = len(text.encode("utf-8"))

    entry: dict[str, Any] = {
        "id": layer.id,
        "title": layer.title,
        "kind": layer.kind,
        "evidence_type": layer.evidence_type,
        "source_refs": list(layer.source_refs),
        "reader_note": layer.reader_note,
        "file": layer.filename,
    }
    if layer.style:
        entry["style"] = layer.style
    if layer.model:
        entry["model"] = layer.model

    limitation: str | None = None

    if original_bytes > max_bytes:
        if layer.kind == "point":
            raise ArtifactError(
                f"Layer titik '{layer.id}' berukuran {original_bytes / 1_048_576:.1f} MB, "
                f"melewati ambang {max_bytes / 1_048_576:.1f} MB. Penyederhanaan geometri "
                "tidak berlaku untuk titik, dan menjatuhkan titik akan memalsukan jumlah "
                "yang dikutip pembaca. Pakai PMTiles untuk layer sebesar ini, atau "
                "persempit wilayah maupun rentang waktu."
            )

        final_text = text
        applied: float | None = None
        for tolerance in SIMPLIFY_TOLERANCES:
            candidate = _dump(_simplify(payload, tolerance))
            applied = tolerance
            final_text = candidate
            if len(candidate.encode("utf-8")) <= max_bytes:
                break

        final_bytes = len(final_text.encode("utf-8"))
        if final_bytes > max_bytes:
            raise ArtifactError(
                f"Layer '{layer.id}' tetap {final_bytes / 1_048_576:.1f} MB setelah "
                f"penyederhanaan maksimum ({SIMPLIFY_TOLERANCES[-1]} derajat). "
                "Pakai PMTiles atau persempit cakupan."
            )

        text = final_text
        entry["simplified"] = {
            "tolerance_deg": applied,
            "original_bytes": original_bytes,
            "final_bytes": final_bytes,
        }
        limitation = (
            f"Geometri layer '{layer.title}' disederhanakan dengan toleransi {applied} derajat "
            f"agar berkas cukup ringan dimuat di koneksi seluler. Batas wilayah yang tampak "
            f"karenanya sedikit lebih kasar dari data aslinya."
        )

    (dataset_dir / str(layer.filename)).write_text(text, encoding="utf-8")
    return entry, limitation


def _write_raster_layer(layer: RasterFramesLayer, dataset_dir: Path) -> dict[str, Any]:
    """Salin frame PNG ke direktori artefak dan kembalikan entri manifes."""
    frames_dir = dataset_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    frame_entries: list[dict[str, str]] = []
    for frame in layer.frames:
        safe_t = frame.t.replace(":", "").replace("-", "").replace("Z", "")
        target_name = f"{layer.id}_{safe_t}{frame.source.suffix or '.png'}"
        shutil.copy2(frame.source, frames_dir / target_name)
        frame_entries.append({"t": frame.t, "file": f"frames/{target_name}"})

    entry: dict[str, Any] = {
        "id": layer.id,
        "title": layer.title,
        "kind": layer.kind,
        "evidence_type": layer.evidence_type,
        "source_refs": list(layer.source_refs),
        "reader_note": layer.reader_note,
        "frames": frame_entries,
        "bounds": [float(v) for v in layer.bounds],
        "value_scale": layer.value_scale,
    }
    if layer.style:
        entry["style"] = layer.style
    if layer.model:
        entry["model"] = layer.model
    return entry


def write_dataset(
    *,
    article: dict[str, Any],
    layers: Sequence[Layer],
    provenance: ProvenanceBuilder,
    base_dir: str | Path | None = None,
    max_vector_bytes: int = DEFAULT_MAX_VECTOR_BYTES,
    schema_version: str | None = None,
) -> Path:
    """Tulis satu artefak lengkap secara atomik dan kembalikan jalur akhirnya.

    `provenance` diterima sebagai builder, bukan sebagai dict yang sudah jadi, supaya
    keterbatasan yang baru diketahui saat penulisan, misalnya penyederhanaan geometri,
    masih dapat masuk ke daftar keterbatasan. Urutannya jadi benar secara konstruksi.
    """
    from . import SCHEMA_VERSION

    if not layers:
        raise ArtifactError("Artefak tanpa layer tidak berguna.")

    slug = article.get("slug")
    version = article.get("version")
    if not slug or version is None:
        raise ArtifactError("article wajib memuat 'slug' dan 'version'.")

    root = Path(base_dir) if base_dir is not None else DEFAULT_BASE_DIR
    target = root / str(slug) / f"v{version}"

    if target.exists():
        raise ArtifactError(
            f"Versi artefak sudah ada: {target}\n"
            "Artefak yang sudah terbit tidak boleh ditimpa. Naikkan article.version dan "
            "sertakan catatan koreksi pada halaman artikel. Requirement 7.1 dan 7.2."
        )

    # Staging dibuat di bawah base_dir supaya berada di sistem berkas yang sama,
    # sehingga pemindahan akhir benar-benar satu operasi rename. Strukturnya
    # meniru struktur akhir agar validator memeriksa jalur yang sama.
    staging_root = root / f".staging-{uuid.uuid4().hex[:12]}"
    staging_dir = staging_root / str(slug) / f"v{version}"

    try:
        staging_dir.mkdir(parents=True)

        manifest_layers: list[dict[str, Any]] = []
        for layer in layers:
            if isinstance(layer, VectorLayer):
                entry, limitation = _write_vector_layer(
                    layer, staging_dir, max_bytes=max_vector_bytes
                )
                if limitation:
                    provenance.add_limitation(limitation)
            elif isinstance(layer, RasterFramesLayer):
                entry = _write_raster_layer(layer, staging_dir)
            else:  # pragma: no cover
                raise ArtifactError(f"Jenis layer tidak dikenal: {type(layer).__name__}")
            manifest_layers.append(entry)

        article_block = dict(article)
        article_block.setdefault("published_at", utc_now())

        document = {
            "schema_version": schema_version or SCHEMA_VERSION,
            "article": article_block,
            "layers": manifest_layers,
            # Provenance dibangun paling akhir, setelah seluruh keterbatasan
            # yang muncul saat penulisan sudah tercatat.
            "provenance": provenance.build(),
        }

        (staging_dir / "dataset.json").write_text(
            json.dumps(document, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        # Gerbang: artefak tidak pernah dipindahkan ke lokasi terbit sebelum lolos.
        result = validate_path(
            staging_dir,
            for_publication=provenance.for_publication,
        )
        if not result.ok:
            details = "\n".join(f"  - {err}" for err in result.errors)
            raise ArtifactError(
                f"Artefak gagal validasi dan tidak diterbitkan:\n{details}"
            )

        target.parent.mkdir(parents=True, exist_ok=True)
        staging_dir.rename(target)
        return target

    except BaseException:
        # Kegagalan tidak boleh meninggalkan artefak separuh jadi di lokasi terbit.
        shutil.rmtree(staging_root, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)
