"""Read-only transform-operation queries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class QueryTransformOperations:
    operation_id: str | None = None
    song_id: str | None = None
    operation_type: str | None = None
    limit: int = 50
    cursor: str | None = None

    def execute(self, service: LibraryService) -> dict[str, Any]:
        if self.operation_id is not None:
            return dict(service.operation(self.operation_id))
        return service.page_operations(
            limit=self.limit,
            cursor=self.cursor,
            song_id=self.song_id,
            operation_type=self.operation_type,
        ).as_dict()


def query_transform_operations(service: LibraryService, **values: Any) -> dict[str, Any]:
    return QueryTransformOperations(**values).execute(service)


__all__ = ["QueryTransformOperations", "query_transform_operations"]
