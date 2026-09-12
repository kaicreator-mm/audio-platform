"""Read-only activity timeline queries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class QueryActivities:
    song_id: str | None = None
    activity_id: str | None = None
    limit: int = 50
    cursor: str | None = None

    def execute(self, service: LibraryService) -> dict[str, Any]:
        if self.activity_id is not None:
            return dict(service.activity(self.activity_id))
        if self.song_id is None:
            raise ValueError("song_id is required for an activity page")
        return service.page_activities(
            limit=self.limit,
            cursor=self.cursor,
            song_id=self.song_id,
        ).as_dict()


def query_activities(service: LibraryService, **values: Any) -> dict[str, Any]:
    return QueryActivities(**values).execute(service)


__all__ = ["QueryActivities", "query_activities"]
