"""Perakit provenance.

Requirement 2.2 mewajibkan provenance dihasilkan dari kode, bukan ditulis tangan,
supaya isinya tidak dapat menyimpang dari data yang sebenarnya dipakai. Modul ini
adalah satu-satunya jalan sah untuk merakit blok `provenance` pada `dataset.json`.

Pembagian tanggung jawab yang dipegang ketat:

- metadata STATIS (lisensi, atribusi, resolusi, latensi) selalu dari `data_sources.yml`
- metadata RUNTIME (waktu pengambilan, jumlah rekaman, endpoint) dari penelepon
- metadata LINGKUNGAN (commit, waktu jalan, berkas lock, URL run CI) dideteksi sendiri

Penelepon tidak pernah bisa mengarang lisensi, dan tidak perlu mengingat keterbatasan
baku sebuah sumber, karena keduanya disuntikkan otomatis dari registri.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .hazards import HazardProfile, HazardRegistry
from .sources.registry import SourceRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]
LOCK_FILE = "environment.lock.yml"
FALLBACK_ENV_FILE = "environment.yml"

# Penanda commit untuk jalan lokal di luar git. Sengaja dibuat jelas bukan sha,
# supaya tidak pernah tersamar sebagai artefak yang dapat direproduksi.
UNVERSIONED = "unversioned-local"


class ProvenanceError(Exception):
    """Provenance tidak dapat dirakit secara sah."""


def utc_now() -> str:
    """Cap waktu UTC ISO-8601 dengan sufiks Z.

    Seluruh cap waktu artefak memakai UTC. Konversi ke WIB hanya terjadi di lapis
    sajian, supaya perbandingan antar artefak tidak pernah ambigu.
    """
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _run_git(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def git_state() -> tuple[str | None, bool]:
    """Kembalikan (commit sha, apakah working tree kotor).

    Working tree kotor berarti sha tidak menggambarkan kode yang benar-benar
    dijalankan. Itu lubang reproducibility, jadi penerbitan menolaknya.
    """
    sha = _run_git("rev-parse", "HEAD")
    if sha is None:
        return None, False
    status = _run_git("status", "--porcelain")
    return sha, bool(status)


def ci_run_url() -> str | None:
    """URL run CI bila dijalankan di GitHub Actions."""
    server = os.environ.get("GITHUB_SERVER_URL")
    repo = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID")
    if server and repo and run_id:
        return f"{server}/{repo}/actions/runs/{run_id}"
    return None


@dataclass
class ProvenanceBuilder:
    """Rakit blok `provenance` untuk satu artikel.

    Pemakaian khas di dalam notebook::

        prov = ProvenanceBuilder(
            notebook="notebooks/01_karhutla_kalbar.ipynb",
            hazard="karhutla",
        )
        gdf, meta = fetch_firms(bbox, start, end)
        prov.record_source("firms_viirs_nrt", **meta)
        prov.add_limitation("Analisis dibatasi pada wilayah administratif Kalbar.")
        provenance = prov.build()
    """

    notebook: str
    hazard: str
    for_publication: bool = True
    source_registry: SourceRegistry | None = None
    hazard_registry: HazardRegistry | None = None

    _profile: HazardProfile = field(init=False, repr=False)
    _sources: dict[str, dict[str, Any]] = field(default_factory=dict, init=False, repr=False)
    _code_refs: dict[str, dict[str, Any]] = field(default_factory=dict, init=False, repr=False)
    _limitations: list[str] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.notebook:
            raise ProvenanceError("notebook wajib disebut supaya artefak dapat dilacak asalnya.")

        if self.source_registry is None:
            self.source_registry = SourceRegistry.load()
        if self.hazard_registry is None:
            self.hazard_registry = HazardRegistry.load(source_registry=self.source_registry)

        self._profile = self.hazard_registry.get(self.hazard)

        # Keterbatasan tingkat KONSEP bencana disuntikkan lebih dulu, supaya
        # peringatan standar tidak perlu diulang tiap artikel.
        for item in self._profile.default_limitations:
            self.add_limitation(item)

    @property
    def profile(self) -> HazardProfile:
        return self._profile

    def record_source(
        self,
        ref: str,
        *,
        retrieved_at: str | None = None,
        endpoint: str | None = None,
        record_count: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Catat satu sumber data yang benar-benar dipakai.

        Keterbatasan baku sumber ikut disuntikkan otomatis, sehingga peringatan
        seperti "titik panas bukan konfirmasi kebakaran" tidak dapat lupa ditulis.
        """
        assert self.source_registry is not None  # dijamin __post_init__

        if ref not in self._profile.sources:
            raise ProvenanceError(
                f"Sumber '{ref}' tidak terdaftar pada profil bencana '{self.hazard}'. "
                f"Tambahkan ke hazard_profiles.yml bila memang relevan. "
                f"Sumber pada profil ini: {', '.join(self._profile.sources)}"
            )

        source = self.source_registry.get(ref, for_publication=self.for_publication)
        entry = source.provenance_entry(
            retrieved_at=retrieved_at or utc_now(),
            endpoint=endpoint,
            record_count=record_count,
            extra=extra,
        )
        self._sources[ref] = entry

        for item in source.default_limitations:
            self.add_limitation(item)

        return entry

    def record_code_reference(
        self,
        *,
        ref: str,
        name: str,
        author: str,
        url: str,
        license: str,
        license_status: str,
        role: str,
        commit: str | None = None,
        language: str | None = None,
    ) -> dict[str, Any]:
        """Catat kode pihak ketiga, terpisah dari sumber data.

        Pemisahan ini bukan kerapian. Kode dan data punya rezim lisensi berbeda,
        dan mencampurnya membuat kewajiban atribusi mudah terlewat.
        """
        if license_status not in ("confirmed", "unconfirmed"):
            raise ProvenanceError(
                f"license_status kode '{ref}' harus 'confirmed' atau 'unconfirmed'."
            )
        if self.for_publication and license_status != "confirmed":
            raise ProvenanceError(
                f"Kode pihak ketiga '{ref}' berlisensi belum terkonfirmasi dan tidak boleh "
                "dipakai di artikel terbit. Requirement 11.2: tanpa berkas lisensi, anggap "
                "semua hak dilindungi. Boleh dirujuk, tidak boleh disalin."
            )

        entry: dict[str, Any] = {
            "ref": ref,
            "name": name,
            "author": author,
            "url": url,
            "license": license,
            "license_status": license_status,
            "role": role,
        }
        if commit:
            entry["commit"] = commit
        if language:
            entry["language"] = language

        self._code_refs[ref] = entry
        return entry

    def add_limitation(self, text: str) -> None:
        """Tambahkan satu keterbatasan, tanpa duplikat dan tetap berurutan."""
        cleaned = " ".join(str(text).split())
        if not cleaned:
            return
        if cleaned not in self._limitations:
            self._limitations.append(cleaned)

    def _generated_by(self) -> dict[str, Any]:
        sha, dirty = git_state()

        if sha is None:
            if self.for_publication:
                raise ProvenanceError(
                    "Commit git tidak dapat dibaca, sehingga artefak tidak dapat dilacak "
                    "ke versi kode tertentu. Requirement 2.5 mewajibkannya untuk terbit."
                )
            sha = UNVERSIONED
        elif dirty:
            if self.for_publication:
                raise ProvenanceError(
                    f"Working tree kotor pada commit {sha[:8]}. Artefak terbit harus berasal "
                    "dari tree bersih, kalau tidak commit hash tidak menggambarkan kode yang "
                    "benar-benar berjalan. Commit dulu perubahannya."
                )
            sha = f"{sha}-dirty"

        lock_path = REPO_ROOT / LOCK_FILE
        if lock_path.is_file():
            environment = LOCK_FILE
        elif self.for_publication:
            raise ProvenanceError(
                f"{LOCK_FILE} tidak ada. Requirement 3.2 mewajibkan lingkungan terkunci "
                "supaya orang lain dapat memasang ulang versi yang sama. Hasilkan dengan: "
                "conda env export --no-builds > environment.lock.yml"
            )
        else:
            environment = FALLBACK_ENV_FILE

        generated: dict[str, Any] = {
            "notebook": self.notebook,
            "commit": sha,
            "run_at": utc_now(),
            "environment": environment,
            "runtime": f"python {sys.version_info.major}.{sys.version_info.minor}."
            f"{sys.version_info.micro}",
        }
        run_url = ci_run_url()
        if run_url:
            generated["run_url"] = run_url
        return generated

    def build(self) -> dict[str, Any]:
        """Hasilkan blok `provenance` yang siap divalidasi."""
        if not self._sources:
            raise ProvenanceError(
                "Belum ada sumber data yang dicatat. Artefak tanpa sumber tidak boleh terbit."
            )
        if not self._limitations:
            raise ProvenanceError(
                "Daftar keterbatasan kosong. Requirement 2.3 melarangnya, karena blok "
                "keterbatasan adalah pembeda utama platform ini dari dashboard biasa."
            )

        provenance: dict[str, Any] = {
            "generated_by": self._generated_by(),
            "sources": [self._sources[ref] for ref in sorted(self._sources)],
            "limitations": list(self._limitations),
            "freshness_threshold_hours": self._profile.freshness_threshold_hours,
        }
        if self._code_refs:
            provenance["code_references"] = [
                self._code_refs[ref] for ref in sorted(self._code_refs)
            ]
        return provenance
