"""Validator artefak. Gerbang build platform ini.

Requirement 2.6: artefak tanpa provenance lengkap tidak boleh terbit, dan proses
build harus gagal. Modul ini yang menegakkannya.

Validator menjalankan dua lapis pemeriksaan:

1. **Skema.** Bentuk dokumen, field wajib, enum, dan aturan kondisional.
2. **Semantik.** Hal yang tidak dapat dinyatakan JSON Schema: integritas referensial
   antar cabang dokumen, keberadaan berkas di disk, kewajaran geografis, dan larangan
   lisensi belum terkonfirmasi.

Seluruh galat dikumpulkan sebelum dilaporkan, bukan berhenti di galat pertama, supaya
satu kali jalan cukup untuk memperbaiki semuanya.

Pemakaian:

    python -m newsgis.validate public/data
    python -m newsgis.validate public/data/karhutla-kalbar-2026-08/v1 --explore
"""

from __future__ import annotations

import argparse
import functools
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import jsonschema

from .hazards import HazardProfileError, HazardRegistry
from .schema import DATASET_SCHEMA
from .sources.registry import RegistryError, SourceRegistry

DATASET_FILENAME = "dataset.json"
SHA_PATTERN = re.compile(r"^[0-9a-f]{7,40}$")

LON_MIN, LON_MAX = -180.0, 180.0
LAT_MIN, LAT_MAX = -90.0, 90.0


@dataclass
class ValidationResult:
    """Hasil validasi satu artefak."""

    path: Path
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def _parse_iso(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except (ValueError, AttributeError):
        return None


def _check_schema(document: Any, result: ValidationResult) -> bool:
    """Validasi terhadap skema. Kembalikan True bila lolos."""
    cls = jsonschema.validators.validator_for(DATASET_SCHEMA)
    validator = cls(DATASET_SCHEMA, format_checker=cls.FORMAT_CHECKER)

    errors = sorted(validator.iter_errors(document), key=lambda e: list(e.absolute_path))
    for err in errors:
        location = "/".join(str(part) for part in err.absolute_path) or "(akar)"
        result.error(f"skema: {location}: {err.message}")
    return not errors


def _check_bbox(bbox: Any, label: str, result: ValidationResult) -> None:
    if not isinstance(bbox, list) or len(bbox) != 4:
        return  # sudah ditangkap skema
    west, south, east, north = bbox
    if not (LON_MIN <= west <= LON_MAX and LON_MIN <= east <= LON_MAX):
        result.error(f"{label}: bujur di luar rentang {LON_MIN}..{LON_MAX}: {west}, {east}")
    if not (LAT_MIN <= south <= LAT_MAX and LAT_MIN <= north <= LAT_MAX):
        result.error(f"{label}: lintang di luar rentang {LAT_MIN}..{LAT_MAX}: {south}, {north}")
    if west >= east:
        result.error(
            f"{label}: barat ({west}) harus lebih kecil dari timur ({east}). "
            "Urutan bbox adalah [barat, selatan, timur, utara]."
        )
    if south >= north:
        result.error(
            f"{label}: selatan ({south}) harus lebih kecil dari utara ({north}). "
            "Urutan bbox adalah [barat, selatan, timur, utara]."
        )


def _check_article(document: dict, result: ValidationResult, dataset_dir: Path) -> None:
    article = document.get("article", {})

    _check_bbox(article.get("region", {}).get("bbox"), "article.region.bbox", result)

    period = article.get("event_period", {})
    start = _parse_date(period.get("start", ""))
    end = _parse_date(period.get("end", ""))
    if start and end and start > end:
        result.error(f"article.event_period: start ({start}) melewati end ({end}).")

    # Jalur artefak harus mencerminkan slug dan versi, supaya tautan lama tidak
    # berubah makna. Requirement 7.3.
    slug = article.get("slug")
    version = article.get("version")
    if slug and version is not None:
        expected_dir = f"v{version}"
        if dataset_dir.name != expected_dir:
            result.error(
                f"article.version={version} tetapi direktori bernama '{dataset_dir.name}', "
                f"seharusnya '{expected_dir}'."
            )
        if dataset_dir.parent.name != slug:
            result.error(
                f"article.slug='{slug}' tetapi direktori induk bernama "
                f"'{dataset_dir.parent.name}'."
            )


def _check_layers(document: dict, result: ValidationResult, dataset_dir: Path) -> None:
    layers = document.get("layers", [])
    provenance = document.get("provenance", {})

    source_refs = {
        src.get("ref") for src in provenance.get("sources", []) if isinstance(src, dict)
    }
    has_code_refs = bool(provenance.get("code_references"))

    seen_ids: set[str] = set()

    for index, layer in enumerate(layers):
        if not isinstance(layer, dict):
            continue
        label = f"layers[{index}]"
        layer_id = layer.get("id")

        if layer_id:
            if layer_id in seen_ids:
                result.error(f"{label}: id '{layer_id}' terduplikat.")
            seen_ids.add(layer_id)
            label = f"layers[{index}] ({layer_id})"

        # Integritas referensial antar cabang dokumen.
        # Mendukung source_refs (baru, array) dan source_ref (lama, string tunggal).
        layer_refs: list[str] = []
        if isinstance(layer.get("source_refs"), list):
            layer_refs = [r for r in layer["source_refs"] if isinstance(r, str)]
        elif isinstance(layer.get("source_ref"), str):
            layer_refs = [layer["source_ref"]]

        for ref in layer_refs:
            if ref not in source_refs:
                result.error(
                    f"{label}: source_refs menyebut '{ref}' yang tidak ada di "
                    f"provenance.sources. "
                    f"Yang tercatat: {', '.join(sorted(r for r in source_refs if r)) or '(kosong)'}"
                )

        # Keberadaan berkas di disk.
        if layer.get("kind") in ("point", "line", "polygon"):
            filename = layer.get("file")
            if filename and not (dataset_dir / filename).is_file():
                result.error(f"{label}: berkas '{filename}' tidak ada di {dataset_dir}.")

        if layer.get("kind") == "raster_frames":
            _check_bbox(layer.get("bounds"), f"{label}.bounds", result)

            scale = layer.get("value_scale") or {}
            if "min" in scale and "max" in scale and scale["min"] >= scale["max"]:
                result.error(
                    f"{label}.value_scale: min ({scale['min']}) harus lebih kecil dari "
                    f"max ({scale['max']})."
                )

            previous: datetime | None = None
            for frame_index, frame in enumerate(layer.get("frames", [])):
                if not isinstance(frame, dict):
                    continue
                filename = frame.get("file")
                if filename and not (dataset_dir / filename).is_file():
                    result.error(
                        f"{label}.frames[{frame_index}]: berkas '{filename}' "
                        f"tidak ada di {dataset_dir}."
                    )
                current = _parse_iso(frame.get("t", ""))
                if current and previous and current <= previous:
                    result.error(
                        f"{label}.frames[{frame_index}]: waktu '{frame.get('t')}' tidak "
                        "lebih besar dari frame sebelumnya. Frame harus urut menaik."
                    )
                if current:
                    previous = current

        # Reproduksi metode akademik wajib menyertakan atribusi kodenya.
        model = layer.get("model") or {}
        if model.get("tier") == "academic_reproduction" and not has_code_refs:
            result.error(
                f"{label}: model.tier 'academic_reproduction' mensyaratkan "
                "provenance.code_references, supaya penulis metode yang direproduksi "
                "tercatat. Requirement 11.4."
            )


def _check_provenance(
    document: dict,
    result: ValidationResult,
    *,
    for_publication: bool,
    hazards: HazardRegistry | None,
) -> None:
    provenance = document.get("provenance", {})
    article = document.get("article", {})

    generated = provenance.get("generated_by", {})
    commit = generated.get("commit", "")
    if for_publication:
        if not SHA_PATTERN.match(commit):
            result.error(
                f"provenance.generated_by.commit '{commit}' bukan commit hash yang sah. "
                "Artefak terbit harus dapat dilacak ke versi kode tertentu."
            )
        if not generated.get("environment", "").endswith(".lock.yml"):
            result.error(
                "provenance.generated_by.environment harus menunjuk berkas lock, supaya "
                "orang lain dapat memasang ulang versi dependensi yang sama."
            )

    # Larangan lisensi belum terkonfirmasi di mode terbit.
    if for_publication:
        for src in provenance.get("sources", []):
            if isinstance(src, dict) and src.get("license_status") != "confirmed":
                result.error(
                    f"provenance.sources: '{src.get('ref')}' berstatus lisensi "
                    f"'{src.get('license_status')}' dan tidak boleh terbit."
                )
        for code in provenance.get("code_references", []):
            if isinstance(code, dict) and code.get("license_status") != "confirmed":
                result.error(
                    f"provenance.code_references: '{code.get('ref')}' berstatus lisensi "
                    f"'{code.get('license_status')}' dan tidak boleh terbit. Tanpa berkas "
                    "lisensi, anggap semua hak dilindungi."
                )

    # Cap waktu pengambilan tidak boleh di masa depan.
    run_at = _parse_iso(generated.get("run_at", ""))
    for src in provenance.get("sources", []):
        if not isinstance(src, dict):
            continue
        retrieved = _parse_iso(src.get("retrieved_at", ""))
        if retrieved and run_at and retrieved > run_at:
            result.error(
                f"provenance.sources: '{src.get('ref')}' punya retrieved_at "
                f"({src.get('retrieved_at')}) setelah run_at ({generated.get('run_at')})."
            )

    # Validasi silang ke profil bencana.
    hazard = article.get("hazard")
    if hazard and hazards is not None:
        try:
            profile = hazards.get(hazard)
        except HazardProfileError as exc:
            result.error(f"article.hazard: {exc}")
            return

        threshold = provenance.get("freshness_threshold_hours")
        if threshold is not None and threshold != profile.freshness_threshold_hours:
            result.error(
                f"provenance.freshness_threshold_hours ({threshold}) berbeda dari profil "
                f"bencana '{hazard}' ({profile.freshness_threshold_hours}). Nilai ini "
                "harus berasal dari hazard_profiles.yml, bukan ditulis tangan."
            )

        for src in provenance.get("sources", []):
            if isinstance(src, dict) and src.get("ref") not in profile.sources:
                result.error(
                    f"provenance.sources: '{src.get('ref')}' tidak terdaftar pada profil "
                    f"bencana '{hazard}'."
                )


def load_hazard_registry() -> tuple[HazardRegistry | None, str | None]:
    """Muat profil bencana untuk validasi silang.

    Kegagalan memuat dikembalikan sebagai pesan, tidak ditelan. Tanpa profil
    bencana, validasi silang tidak berjalan, dan itu harus terlihat.
    """
    try:
        return HazardRegistry.load(source_registry=SourceRegistry.load()), None
    except (HazardProfileError, RegistryError) as exc:
        return None, str(exc)


@functools.lru_cache(maxsize=1)
def _cached_hazard_registry() -> tuple[HazardRegistry | None, str | None]:
    """Cache registri supaya validasi ratusan artefak tidak memuat ulang YAML."""
    return load_hazard_registry()


def validate_document(
    document: Any,
    *,
    dataset_dir: Path,
    for_publication: bool = True,
    hazards: HazardRegistry | None = None,
) -> ValidationResult:
    """Validasi satu dokumen `dataset.json` yang sudah diurai.

    `hazards` boleh disuntikkan untuk pengujian. Bila tidak, profil bencana dimuat
    sendiri. Yang sengaja dihindari: melewatkan validasi silang secara diam-diam
    hanya karena penelepon tidak menyediakan registrinya.
    """
    result = ValidationResult(path=dataset_dir / DATASET_FILENAME)

    registry_error: str | None = None
    if hazards is None:
        hazards, registry_error = _cached_hazard_registry()

    if registry_error is not None:
        message = f"validasi silang ke profil bencana tidak berjalan: {registry_error}"
        # Di mode terbit, hilangnya validasi silang adalah kegagalan. Artefak bisa
        # menyebut bencana atau sumber yang tidak terdaftar tanpa terdeteksi.
        if for_publication:
            result.error(message)
        else:
            result.warn(message)

    if not _check_schema(document, result):
        # Pemeriksaan semantik mengandaikan bentuk dokumen sudah benar. Melanjutkan
        # di atas dokumen yang bentuknya salah hanya menghasilkan galat turunan.
        return result

    _check_article(document, result, dataset_dir)
    _check_layers(document, result, dataset_dir)
    _check_provenance(
        document,
        result,
        for_publication=for_publication,
        hazards=hazards,
    )
    return result


def validate_path(
    path: str | Path,
    *,
    for_publication: bool = True,
    hazards: HazardRegistry | None = None,
) -> ValidationResult:
    """Validasi satu artefak, diberi jalur `dataset.json` atau direktorinya."""
    target = Path(path)
    if target.is_dir():
        target = target / DATASET_FILENAME

    dataset_dir = target.parent
    result = ValidationResult(path=target)

    if not target.is_file():
        result.error(f"{DATASET_FILENAME} tidak ditemukan di {dataset_dir}")
        return result

    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result.error(f"{DATASET_FILENAME} bukan JSON yang sah: {exc}")
        return result

    return validate_document(
        document,
        dataset_dir=dataset_dir,
        for_publication=for_publication,
        hazards=hazards,
    )


def discover_datasets(root: str | Path) -> list[Path]:
    """Temukan seluruh `dataset.json` di bawah sebuah jalur."""
    target = Path(root)
    if target.is_file():
        return [target]
    if (target / DATASET_FILENAME).is_file():
        return [target / DATASET_FILENAME]
    return sorted(target.rglob(DATASET_FILENAME))


def validate_all(
    roots: Iterable[str | Path],
    *,
    for_publication: bool = True,
) -> list[ValidationResult]:
    """Validasi seluruh artefak di bawah beberapa jalur."""
    results: list[ValidationResult] = []
    for root in roots:
        found = discover_datasets(root)
        if not found:
            missing = ValidationResult(path=Path(root))
            missing.error(f"tidak ada {DATASET_FILENAME} di bawah {root}")
            results.append(missing)
            continue
        for dataset in found:
            results.append(validate_path(dataset, for_publication=for_publication))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="newsgis-validate",
        description=(
            "Validasi artefak dataset.json. Gerbang build: keluar dengan kode bukan nol "
            "bila ada artefak yang tidak memenuhi kontrak."
        ),
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="Jalur dataset.json, direktori artefak, atau akar yang ditelusuri rekursif.",
    )
    parser.add_argument(
        "--explore",
        action="store_true",
        help=(
            "Longgarkan pemeriksaan khusus penerbitan: izinkan lisensi belum "
            "terkonfirmasi, commit lokal, dan lingkungan tanpa berkas lock. "
            "JANGAN dipakai di CI penerbitan."
        ),
    )
    args = parser.parse_args(argv)

    results = validate_all(args.paths, for_publication=not args.explore)

    failed = 0
    for result in results:
        if result.ok:
            print(f"OK    {result.path}")
            for warning in result.warnings:
                print(f"        peringatan: {warning}")
        else:
            failed += 1
            print(f"GAGAL {result.path}")
            for error in result.errors:
                print(f"        {error}")

    mode = "eksplorasi" if args.explore else "terbit"
    print(f"\n{len(results)} artefak diperiksa dalam mode {mode}, {failed} gagal.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
