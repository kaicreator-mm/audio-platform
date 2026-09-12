"""Assets and their attachment to versions."""

from __future__ import annotations

from dataclasses import dataclass

from .names import qualified
from .timeline import CANONICAL_SAMPLE_RATE

AUDIO_MASTER = "audio.master"
AUDIO_PREVIEW = "audio.preview"
AUDIO_SOURCE = "audio.source"

_REGISTERED_ROLES: set[str] = {AUDIO_MASTER, AUDIO_PREVIEW, AUDIO_SOURCE}


class UnknownRole(ValueError):
    pass


def register_role(role: str) -> str:
    _REGISTERED_ROLES.add(qualified(role))
    return role


def registered_roles() -> frozenset[str]:
    return frozenset(_REGISTERED_ROLES)


@dataclass(frozen=True, slots=True)
class Asset:
    """An immutable blob. Identity is its content hash."""

    id: str
    content_hash: str
    media_type: str
    storage_uri: str
    duration_samples: int | None = None
    sample_rate: int | None = None
    channels: int | None = None
    is_canonical: bool = False

    def __post_init__(self) -> None:
        if not self.is_canonical:
            return
        # A boolean the caller simply asserts is worthless: an asset could claim
        # to be canonical at 44.1 kHz, and every sample index derived from it
        # would then be ~8.8% wrong with nothing to catch it.
        if self.sample_rate != CANONICAL_SAMPLE_RATE:
            raise ValueError(
                f"a canonical asset must be at {CANONICAL_SAMPLE_RATE} Hz, got {self.sample_rate}"
            )
        for field_name in ("duration_samples", "channels"):
            if getattr(self, field_name) is None:
                raise ValueError(f"a canonical asset must declare {field_name}")


@dataclass(frozen=True, slots=True)
class VersionAsset:
    asset_id: str
    role: str

    def __post_init__(self) -> None:
        if self.role not in _REGISTERED_ROLES:
            raise UnknownRole(
                f"{self.role!r} is not registered; verticals call register_role() at import time"
            )
