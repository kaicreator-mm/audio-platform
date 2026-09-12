from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class AssetRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, asset_id: str) -> Mapping[str, Any] | None:
        return self.store.get_asset(asset_id)

    def add(self, asset: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.create_asset(**dict(asset))

    def list_page(self, *, after: str | None = None, limit: int = 50):
        if hasattr(self.store, "_page"):
            return self.store._page(self.store.assets, limit=limit, cursor=after)
        items = list(self.store.assets.values()) if hasattr(self.store.assets, "values") else []
        return items[:limit], None


__all__ = ["AssetRepository"]
