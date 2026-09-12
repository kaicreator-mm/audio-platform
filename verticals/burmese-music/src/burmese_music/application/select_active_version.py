"""Optimistic active-version selection command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import ApplicationConflict, LibraryService


@dataclass(frozen=True, slots=True)
class SelectActiveVersion:
    operator_id: str
    song_id: str
    version_id: str
    expected_song_revision: int

    def execute(self, service: LibraryService) -> dict[str, Any]:
        try:
            return dict(
                service.select_version(self.song_id, self.version_id, self.expected_song_revision)
            )
        except KeyError as exc:
            raise ApplicationConflict(
                "version does not belong to song", code="version_song_mismatch"
            ) from exc


def select_active_version(service: LibraryService, **values: Any) -> dict[str, Any]:
    return SelectActiveVersion(**values).execute(service)


__all__ = ["SelectActiveVersion", "select_active_version"]
