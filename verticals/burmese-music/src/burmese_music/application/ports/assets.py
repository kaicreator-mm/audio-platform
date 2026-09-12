from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol


class AssetRepository(Protocol):
    def get(self, asset_id: str) -> Mapping[str, object] | None: ...
    def add(self, asset: Mapping[str, object]) -> Mapping[str, object]: ...
    def list_page(
        self, *, after: str | None = None, limit: int = 50
    ) -> tuple[Sequence[Mapping[str, object]], str | None]: ...


__all__ = ["AssetRepository"]
