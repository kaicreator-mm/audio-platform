"""Mutable alias adapter: CAS moves over the Harness store."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ._fields import _require


class HarnessAliasRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def set(self, alias: Mapping[str, Any], *, expected_revision: int) -> dict[str, Any]:
        return self.store.set_alias(
            package_id=str(_require(alias, "package_id")),
            alias=str(_require(alias, "alias")),
            version_id=str(_require(alias, "version_id")),
            updated_at=str(_require(alias, "updated_at")),
            updated_by=str(_require(alias, "updated_by")),
            expected_revision=expected_revision,
        )

    def get(self, package_id: str, alias: str) -> dict[str, Any] | None:
        return self.store.get_alias(package_id, str(alias))

    def list_for_package(self, package_id: str) -> list[dict[str, Any]]:
        return self.store.list_aliases_for_package(package_id)


__all__ = ["HarnessAliasRepository"]
