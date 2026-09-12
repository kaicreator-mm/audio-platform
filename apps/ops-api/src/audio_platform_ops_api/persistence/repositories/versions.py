"""Immutable version adapter: narrow surface over the Harness store."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ._fields import _require


class HarnessVersionRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def add(self, version: Mapping[str, Any]) -> dict[str, Any]:
        primitive_ids: Sequence[Any] = version.get("primitive_ids", ())
        if not primitive_ids:
            raise ValueError("a version requires at least one primitive id")
        return self.store.create_version(
            package_id=str(_require(version, "package_id")),
            version=str(_require(version, "version")),
            status=str(_require(version, "status")),
            execution_mode=str(_require(version, "execution_mode")),
            risk_level=str(_require(version, "risk_level")),
            primitive_ids=[str(v) for v in primitive_ids],
            created_at=str(_require(version, "created_at")),
            created_by=str(_require(version, "created_by")),
            updated_at=version.get("updated_at"),
        )

    def get(self, version_id: str) -> dict[str, Any] | None:
        return self.store.get_version(version_id)

    def list_for_package(self, package_id: str) -> list[dict[str, Any]]:
        return self.store.list_versions_for_package(package_id)

    def transition_status(
        self,
        version_id: str,
        *,
        to: str,
        at: str,
        expected_status: str,
    ) -> dict[str, Any]:
        return self.store.transition_version_status(
            version_id, to_status=str(to), at=at, expected_status=str(expected_status)
        )


__all__ = ["HarnessVersionRepository"]
