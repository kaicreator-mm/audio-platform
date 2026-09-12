from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TrackVersion:
    id: str
    work_id: str
    assets_json: dict[str, str]
    created_at: str = ""

    __tablename__ = "track_versions"


@dataclass(frozen=True, slots=True)
class VersionLifecycle:
    version_id: str
    state: str = "draft"
    updated_at: str = ""

    __tablename__ = "version_lifecycle"
