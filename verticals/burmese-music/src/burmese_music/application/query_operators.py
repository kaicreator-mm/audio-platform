"""Read-only operator queries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class QueryOperators:
    operator_id: str | None = None
    role: str | None = None
    disabled: bool | None = None
    limit: int = 50
    cursor: str | None = None

    def execute(self, service: LibraryService) -> dict[str, Any]:
        if self.operator_id is not None:
            return dict(service.operator(self.operator_id))
        return service.page_operators(
            limit=self.limit,
            cursor=self.cursor,
            role=self.role,
            disabled=self.disabled,
        ).as_dict()


def query_operators(service: LibraryService, **values: Any) -> dict[str, Any]:
    return QueryOperators(**values).execute(service)


__all__ = ["QueryOperators", "query_operators"]
