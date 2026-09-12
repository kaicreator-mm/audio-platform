from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Asset:
    id: str
    kind: str
    object_uri: str
    content_hash: str
    size_bytes: int
    media_type: str
    sample_rate_hz: int | None = None
    frame_count: int | None = None
    created_by: str = ""
    created_at: str = ""

    __tablename__ = "assets"


@dataclass(frozen=True, slots=True)
class VersionAsset:
    version_id: str
    role: str
    asset_id: str
    created_at: str = ""

    __tablename__ = "version_assets"
