"""Pemuat registri sumber data.

Registri adalah rujukan tunggal untuk lisensi, atribusi, dan karakteristik setiap
sumber data. Notebook tidak boleh menuliskan metadata itu secara literal, sehingga
satu koreksi di `data_sources.yml` memperbaiki seluruh artikel sekaligus.

Pemuat ini sengaja *fail closed*: `get()` menolak sumber berlisensi belum
terkonfirmasi kecuali penelepon secara eksplisit menyatakan sedang bereksplorasi.
Lupa menyatakan mode menghasilkan penolakan, bukan penerbitan diam-diam.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[3] / "data_sources.yml"

# Field yang wajib ada pada setiap entri sumber. Kekurangan salah satu adalah galat
# konfigurasi dan harus terdeteksi saat memuat, bukan saat artikel hendak terbit.
REQUIRED_FIELDS = (
    "name",
    "institution",
    "url",
    "license",
    "license_status",
    "attribution",
    "spatial_resolution",
    "temporal_resolution",
    "latency",
)

VALID_LICENSE_STATUS = ("confirmed", "unconfirmed")


class RegistryError(Exception):
    """Registri tidak dapat dimuat atau strukturnya tidak sah."""


class UnconfirmedLicenseError(RegistryError):
    """Sumber berlisensi belum terkonfirmasi dipakai dalam konteks penerbitan."""


@dataclass(frozen=True)
class Credentials:
    """Kredensial yang dibutuhkan sebuah sumber.

    Nilai kredensial tidak pernah disimpan di sini. Yang disimpan hanya nama
    variabel lingkungan dan petunjuk cara memperolehnya secara gratis.
    """

    env: tuple[str, ...]
    how_to_get: str


@dataclass(frozen=True)
class DataSource:
    """Satu entri sumber data beserta metadata statisnya."""

    ref: str
    name: str
    institution: str
    url: str
    license: str
    license_status: str
    attribution: str
    spatial_resolution: str
    temporal_resolution: str
    latency: str
    default_limitations: tuple[str, ...] = ()
    credentials: Credentials | None = None

    @property
    def is_confirmed(self) -> bool:
        return self.license_status == "confirmed"

    def provenance_entry(
        self,
        *,
        retrieved_at: str,
        endpoint: str | None = None,
        record_count: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Rakit entri `provenance.sources` untuk `dataset.json`.

        Metadata statis diambil dari registri, metadata runtime diberikan penelepon.
        Pemisahan ini yang membuat provenance mustahil menyimpang dari registri.
        """
        entry: dict[str, Any] = {
            "ref": self.ref,
            "name": self.name,
            "institution": self.institution,
            "license": self.license,
            "license_status": self.license_status,
            "attribution": self.attribution,
            "spatial_resolution": self.spatial_resolution,
            "temporal_resolution": self.temporal_resolution,
            "latency": self.latency,
            "retrieved_at": retrieved_at,
        }
        entry["endpoint"] = endpoint if endpoint else self.url
        if record_count is not None:
            entry["record_count"] = record_count
        if extra:
            entry.update(extra)
        return entry


@dataclass
class SourceRegistry:
    """Kumpulan sumber data yang dimuat dari `data_sources.yml`."""

    sources: dict[str, DataSource] = field(default_factory=dict)
    schema_version: str = ""
    path: Path | None = None

    @classmethod
    def load(cls, path: str | Path | None = None) -> SourceRegistry:
        registry_path = Path(path) if path is not None else DEFAULT_REGISTRY_PATH
        if not registry_path.is_file():
            raise RegistryError(f"Registri sumber data tidak ditemukan: {registry_path}")

        try:
            raw = yaml.safe_load(registry_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise RegistryError(f"Registri tidak dapat diurai sebagai YAML: {exc}") from exc

        if not isinstance(raw, dict):
            raise RegistryError("Akar registri harus berupa pemetaan.")

        entries = raw.get("sources")
        if not isinstance(entries, dict) or not entries:
            raise RegistryError("Registri harus memuat kunci 'sources' yang tidak kosong.")

        sources: dict[str, DataSource] = {}
        for ref, payload in entries.items():
            sources[ref] = cls._parse_source(ref, payload)

        return cls(
            sources=sources,
            schema_version=str(raw.get("schema_version", "")),
            path=registry_path,
        )

    @staticmethod
    def _parse_source(ref: str, payload: Any) -> DataSource:
        if not isinstance(payload, dict):
            raise RegistryError(f"Sumber '{ref}' harus berupa pemetaan.")

        missing = [key for key in REQUIRED_FIELDS if not payload.get(key)]
        if missing:
            raise RegistryError(f"Sumber '{ref}' kekurangan field wajib: {', '.join(missing)}")

        status = payload["license_status"]
        if status not in VALID_LICENSE_STATUS:
            raise RegistryError(
                f"Sumber '{ref}' punya license_status '{status}'. "
                f"Nilai yang sah: {', '.join(VALID_LICENSE_STATUS)}"
            )

        credentials = None
        cred_payload = payload.get("credentials")
        if cred_payload is not None:
            if not isinstance(cred_payload, dict):
                raise RegistryError(f"Sumber '{ref}': 'credentials' harus berupa pemetaan.")
            env = cred_payload.get("env") or []
            if isinstance(env, str):
                env = [env]
            how_to_get = cred_payload.get("how_to_get")
            if not how_to_get:
                raise RegistryError(
                    f"Sumber '{ref}' mensyaratkan kredensial tetapi tidak menjelaskan "
                    "cara memperolehnya. Requirement 3.4 mewajibkan penjelasan itu."
                )
            credentials = Credentials(env=tuple(env), how_to_get=str(how_to_get).strip())

        limitations = payload.get("default_limitations") or []
        if not isinstance(limitations, list):
            raise RegistryError(f"Sumber '{ref}': 'default_limitations' harus berupa daftar.")

        return DataSource(
            ref=ref,
            name=payload["name"],
            institution=payload["institution"],
            url=payload["url"],
            license=payload["license"],
            license_status=status,
            attribution=payload["attribution"],
            spatial_resolution=payload["spatial_resolution"],
            temporal_resolution=payload["temporal_resolution"],
            latency=payload["latency"],
            default_limitations=tuple(str(item) for item in limitations),
            credentials=credentials,
        )

    def get(self, ref: str, *, for_publication: bool = True) -> DataSource:
        """Ambil satu sumber.

        `for_publication` sengaja berdefault True supaya lupa menyatakan mode
        berakhir dengan penolakan, bukan dengan penerbitan sumber yang lisensinya
        belum jelas.
        """
        try:
            source = self.sources[ref]
        except KeyError:
            available = ", ".join(sorted(self.sources))
            raise RegistryError(
                f"Sumber '{ref}' tidak ada di registri. Yang tersedia: {available}"
            ) from None

        if for_publication and not source.is_confirmed:
            raise UnconfirmedLicenseError(
                f"Sumber '{ref}' berstatus lisensi '{source.license_status}' dan tidak boleh "
                f"dipakai di artikel terbit. Catatan registri: {source.license}\n"
                f"Konfirmasikan lisensinya lalu ubah license_status menjadi 'confirmed', "
                f"atau panggil dengan for_publication=False untuk eksplorasi lokal."
            )
        return source

    def unconfirmed(self) -> tuple[str, ...]:
        """Daftar ref yang lisensinya belum terkonfirmasi, untuk halaman katalog."""
        return tuple(sorted(ref for ref, src in self.sources.items() if not src.is_confirmed))

    def __contains__(self, ref: object) -> bool:
        return ref in self.sources

    def __len__(self) -> int:
        return len(self.sources)
