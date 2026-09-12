"""Create an evaluation run identity without fabricating evaluation evidence."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class CreateEvalRun:
    operator_id: str
    spec_id: str
    spec_hash: str
    candidate: str
    dataset_hash: str
    idempotency_key: str
    objectives: tuple[Mapping[str, Any], ...] = ()

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            service.create_eval_run(
                spec_id=self.spec_id,
                spec_hash=self.spec_hash,
                candidate=self.candidate,
                dataset_hash=self.dataset_hash,
                operator_id=self.operator_id,
                idempotency_key=self.idempotency_key,
                objectives=self.objectives,
            )
        )


def create_eval_run(service: LibraryService, **values: Any) -> dict[str, Any]:
    return CreateEvalRun(**values).execute(service)


__all__ = ["CreateEvalRun", "create_eval_run"]
