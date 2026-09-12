from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol


class SongRepository(Protocol):
    def get(self, song_id: str) -> Mapping[str, Any] | None: ...
    def add(self, song: Mapping[str, Any]) -> Mapping[str, Any]: ...
    def save(self, song: Mapping[str, Any], expected_revision: int) -> Mapping[str, Any]: ...
    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        query: str | None = None,
        status: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...


__all__ = ["SongRepository"]
