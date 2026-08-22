"""Pengujian kontrak artefak itu sendiri.

Skema adalah gerbang build. Kalau skemanya sendiri salah, seluruh jaminan
provenance platform ini kosong. Karena itu skema diuji seperti kode biasa.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from newsgis.schema import (
    DATASET_SCHEMA,
    SCHEMA_PATH,
    build_schema,
    export_schema,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def validator_for(schema: dict) -> jsonschema.protocols.Validator:
    cls = jsonschema.validators.validator_for(schema)
    return cls(schema, format_checker=cls.FORMAT_CHECKER)


def test_skema_sah_menurut_dialeknya() -> None:
    cls = jsonschema.validators.validator_for(DATASET_SCHEMA)
    cls.check_schema(DATASET_SCHEMA)


def test_dialek_yang_dipakai_adalah_2020_12() -> None:
    assert DATASET_SCHEMA["$schema"].endswith("2020-12/schema")


def test_berkas_ekspor_sinkron_dengan_definisi_python() -> None:
    """Berkas JSON adalah artefak turunan. Kalau tertinggal, konsumen non-Python
    memakai kontrak yang berbeda dari yang ditegakkan validator."""
    if not SCHEMA_PATH.is_file():
        pytest.skip("schemas/dataset.schema.json belum diekspor")
    on_disk = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert on_disk == build_schema(), (
        "schemas/dataset.schema.json tertinggal dari newsgis.schema. "
        "Jalankan: python -m newsgis.schema"
    )


def test_export_schema_menulis_json_yang_dapat_diurai(tmp_path: Path) -> None:
    target = export_schema(tmp_path / "nested" / "dataset.schema.json")
    assert target.is_file()
    assert json.loads(target.read_text(encoding="utf-8")) == build_schema()


def test_seluruh_ref_internal_dapat_diselesaikan() -> None:
    """$ref menggantung tidak terdeteksi check_schema, jadi diperiksa manual."""
    defs = set(DATASET_SCHEMA["$defs"])
    found: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str):
                found.append(ref)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(DATASET_SCHEMA)
    assert found, "skema tidak memakai $ref sama sekali, kemungkinan salah rakit"
    for ref in found:
        assert ref.startswith("#/$defs/"), f"$ref non-lokal tidak diizinkan: {ref}"
        assert ref.split("/")[-1] in defs, f"$ref menggantung: {ref}"


def test_setiap_def_terpakai() -> None:
    """Definisi yang tidak pernah dirujuk adalah sisa refactor, bukan kontrak."""
    used: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str):
                used.add(ref.split("/")[-1])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(DATASET_SCHEMA)
    unused = set(DATASET_SCHEMA["$defs"]) - used
    assert not unused, f"definisi tidak terpakai: {sorted(unused)}"
