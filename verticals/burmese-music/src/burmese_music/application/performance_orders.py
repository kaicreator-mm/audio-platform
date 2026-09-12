"""Performance-order commands for the internal recording workflow."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class CreatePerformanceOrder:
    operator_id: str
    version_id: str
    assignments: Sequence[Mapping[str, Any]] = ()
    performer_task_id: str | None = None
    clone_licence_id: str | None = None
    idempotency_key: str | None = None

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            service.create_performance_order(
                operator_id=self.operator_id,
                version_id=self.version_id,
                assignments=self.assignments,
                performer_task_id=self.performer_task_id,
                clone_licence_id=self.clone_licence_id,
                idempotency_key=self.idempotency_key,
            )
        )


def create_performance_order(service: LibraryService, **values: Any) -> dict[str, Any]:
    return CreatePerformanceOrder(**values).execute(service)


__all__ = ["CreatePerformanceOrder", "create_performance_order"]
