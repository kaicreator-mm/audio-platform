"""Package registry adapter: narrow surface over the Harness store."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ._fields import _require


class HarnessPackageRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def add(self, package: Mapping[str, Any]) -> dict[str, Any]:
        return self.store.create_package(
            package_id=str(_require(package, "package_id")),
            display_name=str(_require(package, "display_name")),
            description=str(_require(package, "description")),
            depends_on=[str(v) for v in package.get("depends_on", ())],
            created_at=str(_require(package, "created_at")),
            updated_at=str(_require(package, "updated_at")),
        )

    def get(self, package_id: str) -> dict[str, Any] | None:
        return self.store.get_package(package_id)

    def list(self) -> list[dict[str, Any]]:
        return self.store.list_packages()


__all__ = ["HarnessPackageRepository"]
