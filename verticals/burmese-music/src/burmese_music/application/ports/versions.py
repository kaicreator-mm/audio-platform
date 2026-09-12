from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol


class VersionRepository(Protocol):
    def get(self, version_id: str) -> Mapping[str, object] | None: ...
    def add(
        self, version: Mapping[str, object], asset_links: Sequence[Mapping[str, object]]
    ) -> Mapping[str, object]: ...
    def select_active(
        self, song_id: str, version_id: str, expected_song_revision: int
    ) -> Mapping[str, object]: ...
    def finalize(self, version_id: str, expected_state: str = "draft") -> Mapping[str, object]: ...


__all__ = ["VersionRepository"]
