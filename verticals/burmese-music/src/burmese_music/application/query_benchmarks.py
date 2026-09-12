"""Read-only benchmark/profile status queries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class QueryBenchmarks:
    profile_id: str | None = None
    limit: int = 50
    cursor: str | None = None

    def execute(self, service: LibraryService) -> dict[str, Any]:
        if self.profile_id is not None:
            return dict(service.benchmark(self.profile_id))
        return service.page_benchmarks(limit=self.limit, cursor=self.cursor).as_dict()


def query_benchmarks(service: LibraryService, **values: Any) -> dict[str, Any]:
    return QueryBenchmarks(**values).execute(service)


__all__ = ["QueryBenchmarks", "query_benchmarks"]
