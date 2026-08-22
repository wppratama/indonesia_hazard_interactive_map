"""Pengujian struktur notebook.

Notebook mudah rusak tanpa terasa: tag `parameters` hilang saat disimpan ulang, id sel
bertabrakan setelah salin-tempel, atau konstanta `NOTEBOOK` masih menunjuk notebook asal
sehingga provenance mencatat asal yang salah.

Pengujian ini tidak menjalankan notebook. Menjalankannya butuh kredensial dan jaringan,
yang tidak boleh menjadi syarat suite pengujian.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

NOTEBOOK_DIR = Path(__file__).resolve().parents[1] / "notebooks"
NOTEBOOKS = sorted(NOTEBOOK_DIR.glob("*.ipynb"))

# Pola yang menandakan kredensial dituliskan langsung di notebook.
CREDENTIAL_PATTERNS = (
    re.compile(r"MAP_KEY\s*=\s*[\"'][A-Za-z0-9]{16,}[\"']"),
    re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*=\s*[\"'][^\"'\s]{12,}[\"']"),
)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def code_cells(nb: dict) -> list[dict]:
    return [c for c in nb["cells"] if c.get("cell_type") == "code"]


def all_source(nb: dict) -> str:
    return "\n".join("".join(c.get("source", [])) for c in nb["cells"])


def test_ada_notebook() -> None:
    assert NOTEBOOKS, "tidak ada notebook di notebooks/"


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.name)
class TestStrukturNotebook:
    def test_json_sah(self, path: Path) -> None:
        load(path)

    def test_nbformat_4(self, path: Path) -> None:
        nb = load(path)
        assert nb["nbformat"] == 4
        assert nb["nbformat_minor"] >= 5, "id sel butuh nbformat 4.5 atau lebih baru"

    def test_punya_kernelspec(self, path: Path) -> None:
        assert load(path)["metadata"]["kernelspec"]["language"] == "python"

    def test_tepat_satu_sel_parameters(self, path: Path) -> None:
        """papermill butuh tepat satu sel bertag `parameters` untuk menimpa nilai."""
        nb = load(path)
        tagged = [
            c
            for c in nb["cells"]
            if "parameters" in (c.get("metadata", {}).get("tags") or [])
        ]
        assert len(tagged) == 1, f"ditemukan {len(tagged)} sel bertag parameters"
        assert tagged[0]["cell_type"] == "code"

    def test_id_sel_unik(self, path: Path) -> None:
        ids = [c["id"] for c in load(path)["cells"] if "id" in c]
        assert len(ids) == len(set(ids)), "id sel bertabrakan"

    def test_setiap_sel_punya_id(self, path: Path) -> None:
        for index, cell in enumerate(load(path)["cells"]):
            assert cell.get("id"), f"sel ke-{index} tanpa id"

    def test_konstanta_notebook_menunjuk_dirinya_sendiri(self, path: Path) -> None:
        """Kalau NOTEBOOK masih menunjuk notebook asal setelah disalin, provenance
        akan mencatat asal artefak yang salah dan tautannya menyesatkan."""
        source = all_source(load(path))
        match = re.search(r"NOTEBOOK\s*=\s*[\"']([^\"']+)[\"']", source)
        assert match, "notebook tidak menyetel konstanta NOTEBOOK"
        assert match.group(1) == f"notebooks/{path.name}", (
            f"NOTEBOOK menunjuk '{match.group(1)}' padahal berkasnya "
            f"'notebooks/{path.name}'"
        )

    def test_tanpa_kredensial_tertulis(self, path: Path) -> None:
        source = all_source(load(path))
        for pattern in CREDENTIAL_PATTERNS:
            found = pattern.search(source)
            assert not found, f"kredensial diduga tertulis di notebook: {found.group(0)}"

    def test_menyetel_flag_for_publication(self, path: Path) -> None:
        """CI penerbitan menimpanya menjadi True lewat papermill."""
        assert "FOR_PUBLICATION" in all_source(load(path))

    def test_keluaran_tidak_disimpan(self, path: Path) -> None:
        """Keluaran yang ter-commit membuat diff berisik dan dapat membocorkan data.
        Keluaran dihasilkan saat papermill menjalankannya di CI."""
        for cell in code_cells(load(path)):
            assert cell.get("outputs") == [], f"sel {cell.get('id')} menyimpan keluaran"
            assert cell.get("execution_count") is None


class TestNotebookKarhutla:
    PATH = NOTEBOOK_DIR / "01_karhutla_kalbar.ipynb"

    def test_ada(self) -> None:
        assert self.PATH.is_file()

    def test_memakai_kontrak_bukan_tulis_berkas_sendiri(self) -> None:
        """Menulis artefak di luar write_dataset melewati gerbang validasi."""
        source = all_source(load(self.PATH))
        assert "write_dataset" in source
        assert "ProvenanceBuilder" in source
        assert "open(" not in source, "notebook menulis berkas sendiri"

    def test_menanyakan_lebih_dari_satu_satelit(self) -> None:
        """Satu satelit saja berarti sebagian titik panas tidak terlihat."""
        source = all_source(load(self.PATH))
        assert "VIIRS_SNPP_NRT" in source
        assert "VIIRS_NOAA20_NRT" in source

    def test_menyatakan_batas_wilayah_kajian(self) -> None:
        """bbox bukan batas administratif, dan itu harus diakui ke pembaca."""
        source = all_source(load(self.PATH))
        assert "batas administratif" in source

    def test_memvalidasi_ulang_dari_disk(self) -> None:
        assert "validate_path" in all_source(load(self.PATH))


class TestTemplate:
    PATH = NOTEBOOK_DIR / "00_template.ipynb"

    def test_ada(self) -> None:
        assert self.PATH.is_file()

    def test_gagal_keras_bila_dipakai_tanpa_diisi(self) -> None:
        """Template tidak boleh diam-diam menghasilkan artefak kosong."""
        assert "NotImplementedError" in all_source(load(self.PATH))

    def test_menjelaskan_dua_tier_model(self) -> None:
        source = all_source(load(self.PATH))
        assert "institutional_operational" in source
        assert "academic_reproduction" in source
