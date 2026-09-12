"""Write-once snapshot adapter: narrow surface over the Harness store."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ._fields import _require


class HarnessSnapshotRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def add(self, snapshot_payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.store.create_snapshot(
            snapshot_payload,
            snapshot_id=str(_require(snapshot_payload, "snapshot_id")),
            package_id=str(_require(snapshot_payload, "package_id")),
            version_id=str(_require(snapshot_payload, "version_id")),
            compiler_version=str(_require(snapshot_payload, "compiler_version")),
            compiled_at=str(_require(snapshot_payload, "compiled_at")),
            content_hash=str(_require(snapshot_payload, "content_hash")),
        )

    def get(self, snapshot_id: str) -> dict[str, Any] | None:
        return self.store.get_snapshot(snapshot_id)

    def get_for_version(self, version_id: str) -> dict[str, Any] | None:
        return self.store.get_latest_snapshot_for_version(version_id)


__all__ = ["HarnessSnapshotRepository"]
