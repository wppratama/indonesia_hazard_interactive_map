"""Pemuat profil bencana.

Profil bencana yang membuat platform ini multi-bencana tanpa kode khusus per
bencana. Menambah jenis bencana adalah menambah entri di `hazard_profiles.yml`.

Pemuat memvalidasi silang ke registri sumber data, sehingga profil yang menyebut
sumber yang tidak ada gagal saat dimuat, bukan saat notebook sedang berjalan.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .sources.registry import RegistryError, SourceRegistry

DEFAULT_PROFILES_PATH = Path(__file__).resolve().parents[2] / "hazard_profiles.yml"

TRIGGER_SCHEDULED = "scheduled"
TRIGGER_EVENT = "event_triggered"
VALID_TRIGGERS = (TRIGGER_SCHEDULED, TRIGGER_EVENT)


class HazardProfileError(Exception):
    """Profil bencana tidak dapat dimuat atau strukturnya tidak sah."""


@dataclass(frozen=True)
class WatchThreshold:
    """Ambang signifikansi untuk bencana berbasis kejadian.

    Dipakai pemantau untuk memutuskan apakah sebuah kejadian layak dilaporkan ke
    pemelihara. Pemantau tidak pernah menerbitkan artikel, hanya membuka issue.
    """

    min_magnitude: float | None = None
    bbox: tuple[float, float, float, float] | None = None


@dataclass(frozen=True)
class HazardProfile:
    """Satu jenis bencana beserta perilaku pipeline-nya."""

    key: str
    label: str
    trigger: str
    freshness_threshold_hours: int
    authoritative_source: str
    sources: tuple[str, ...]
    default_limitations: tuple[str, ...] = ()
    schedule_cron: str | None = None
    watch_cron: str | None = None
    watch_threshold: WatchThreshold | None = None

    @property
    def is_scheduled(self) -> bool:
        return self.trigger == TRIGGER_SCHEDULED

    @property
    def is_event_triggered(self) -> bool:
        return self.trigger == TRIGGER_EVENT


@dataclass
class HazardRegistry:
    """Kumpulan profil bencana yang dimuat dari `hazard_profiles.yml`."""

    profiles: dict[str, HazardProfile] = field(default_factory=dict)
    schema_version: str = ""
    path: Path | None = None

    @classmethod
    def load(
        cls,
        path: str | Path | None = None,
        *,
        source_registry: SourceRegistry | None = None,
    ) -> HazardRegistry:
        """Muat profil bencana dan validasi silang ke registri sumber data.

        `source_registry` bersifat opsional hanya untuk mempermudah pengujian.
        Pada pemakaian normal, validasi silang selalu dijalankan.
        """
        profiles_path = Path(path) if path is not None else DEFAULT_PROFILES_PATH
        if not profiles_path.is_file():
            raise HazardProfileError(f"Profil bencana tidak ditemukan: {profiles_path}")

        try:
            raw = yaml.safe_load(profiles_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise HazardProfileError(f"Profil tidak dapat diurai sebagai YAML: {exc}") from exc

        if not isinstance(raw, dict):
            raise HazardProfileError("Akar profil bencana harus berupa pemetaan.")

        entries = raw.get("hazards")
        if not isinstance(entries, dict) or not entries:
            raise HazardProfileError("Profil harus memuat kunci 'hazards' yang tidak kosong.")

        registry = source_registry
        if registry is None:
            try:
                registry = SourceRegistry.load()
            except RegistryError as exc:
                raise HazardProfileError(
                    f"Registri sumber data tidak dapat dimuat untuk validasi silang: {exc}"
                ) from exc

        profiles = {key: cls._parse_profile(key, payload, registry) for key, payload in entries.items()}

        return cls(
            profiles=profiles,
            schema_version=str(raw.get("schema_version", "")),
            path=profiles_path,
        )

    @staticmethod
    def _parse_profile(
        key: str,
        payload: Any,
        registry: SourceRegistry,
    ) -> HazardProfile:
        if not isinstance(payload, dict):
            raise HazardProfileError(f"Profil '{key}' harus berupa pemetaan.")

        for required in ("label", "trigger", "freshness_threshold_hours", "authoritative_source"):
            if not payload.get(required):
                raise HazardProfileError(f"Profil '{key}' kekurangan field wajib '{required}'.")

        trigger = payload["trigger"]
        if trigger not in VALID_TRIGGERS:
            raise HazardProfileError(
                f"Profil '{key}' punya trigger '{trigger}'. "
                f"Nilai yang sah: {', '.join(VALID_TRIGGERS)}"
            )

        sources = payload.get("sources") or []
        if not isinstance(sources, list) or not sources:
            raise HazardProfileError(f"Profil '{key}' harus menyebut minimal satu sumber data.")

        # Validasi silang. Profil yang menyebut sumber tak dikenal gagal saat dimuat,
        # bukan saat notebook sedang berjalan di CI.
        unknown = [ref for ref in sources if ref not in registry]
        if unknown:
            raise HazardProfileError(
                f"Profil '{key}' menyebut sumber yang tidak ada di registri: {', '.join(unknown)}"
            )

        if trigger == TRIGGER_SCHEDULED and not payload.get("schedule_cron"):
            raise HazardProfileError(
                f"Profil '{key}' bertrigger 'scheduled' tetapi tidak punya 'schedule_cron'."
            )

        watch_threshold = None
        if trigger == TRIGGER_EVENT:
            if not payload.get("watch_cron"):
                raise HazardProfileError(
                    f"Profil '{key}' bertrigger 'event_triggered' tetapi tidak punya 'watch_cron'."
                )
            raw_threshold = payload.get("watch_threshold")
            if not isinstance(raw_threshold, dict) or not raw_threshold:
                raise HazardProfileError(
                    f"Profil '{key}' bertrigger 'event_triggered' tetapi tidak punya "
                    "'watch_threshold'. Tanpa ambang, pemantau akan melaporkan segalanya."
                )
            bbox = raw_threshold.get("bbox")
            if bbox is not None:
                if not isinstance(bbox, list) or len(bbox) != 4:
                    raise HazardProfileError(
                        f"Profil '{key}': 'bbox' harus berupa daftar empat angka "
                        "[barat, selatan, timur, utara]."
                    )
                bbox = tuple(float(v) for v in bbox)
            min_magnitude = raw_threshold.get("min_magnitude")
            watch_threshold = WatchThreshold(
                min_magnitude=float(min_magnitude) if min_magnitude is not None else None,
                bbox=bbox,
            )

        limitations = payload.get("default_limitations") or []
        if not isinstance(limitations, list):
            raise HazardProfileError(f"Profil '{key}': 'default_limitations' harus berupa daftar.")

        return HazardProfile(
            key=key,
            label=payload["label"],
            trigger=trigger,
            freshness_threshold_hours=int(payload["freshness_threshold_hours"]),
            authoritative_source=payload["authoritative_source"],
            sources=tuple(sources),
            default_limitations=tuple(str(item) for item in limitations),
            schedule_cron=payload.get("schedule_cron"),
            watch_cron=payload.get("watch_cron"),
            watch_threshold=watch_threshold,
        )

    def get(self, key: str) -> HazardProfile:
        try:
            return self.profiles[key]
        except KeyError:
            available = ", ".join(sorted(self.profiles))
            raise HazardProfileError(
                f"Jenis bencana '{key}' tidak ada di profil. Yang tersedia: {available}"
            ) from None

    def __contains__(self, key: object) -> bool:
        return key in self.profiles

    def __len__(self) -> int:
        return len(self.profiles)
