from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


class VersionRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, version_id: str) -> Mapping[str, Any] | None:
        return self.store.get_version(version_id)

    def add(
        self, version: Mapping[str, Any], asset_links: Sequence[Mapping[str, Any]]
    ) -> Mapping[str, Any]:
        first = asset_links[0] if asset_links else {}
        asset = first.get("asset", first)
        asset_id = asset.get("id") if isinstance(asset, Mapping) else None
        if not asset_id:
            raise ValueError("a version requires at least one asset link")
        return self.store.create_version(
            song_id=str(version.get("song_id", version.get("work_id"))),
            asset_id=str(asset_id),
            role=str(first.get("role", "source")),
            operator_id=str(version.get("created_by", "operator_local")),
            version_id=str(version["id"]) if version.get("id") else None,
        )

    def select_active(
        self, song_id: str, version_id: str, expected_song_revision: int
    ) -> Mapping[str, Any]:
        return self.store.select_version(
            song_id, version_id, expected_revision=expected_song_revision
        )

    def finalize(self, version_id: str, expected_state: str = "draft") -> Mapping[str, Any]:
        current = self.get(version_id)
        if current is None:
            raise KeyError(version_id)
        if current.get("state") != expected_state:
            raise RuntimeError("state_conflict")
        return self.store.finalize_version(version_id)


__all__ = ["VersionRepository"]
