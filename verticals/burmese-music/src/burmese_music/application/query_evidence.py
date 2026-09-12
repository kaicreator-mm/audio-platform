"""Read-only immutable evidence queries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class QueryEvidence:
    run_id: str | None = None
    spec_id: str | None = None
    spec_hash: str | None = None
    candidate: str | None = None
    limit: int = 50
    cursor: str | None = None

    def execute(self, service: LibraryService) -> dict[str, Any]:
        if self.run_id is not None:
            return dict(
                service.evidence(
                    self.run_id,
                    spec_id=self.spec_id,
                    spec_hash=self.spec_hash,
                    candidate=self.candidate,
                )
            )
        return service.page_evidence(
            limit=self.limit,
            cursor=self.cursor,
            spec_id=self.spec_id,
            candidate=self.candidate,
        ).as_dict()


def query_evidence(service: LibraryService, **values: Any) -> dict[str, Any]:
    return QueryEvidence(**values).execute(service)


__all__ = ["QueryEvidence", "query_evidence"]
