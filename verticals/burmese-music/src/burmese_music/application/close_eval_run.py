"""Close and evaluate a run through the durable application service."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class CloseEvalRun:
    operator_id: str
    run_id: str
    expected_state: str = "open"

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(service.close_eval_run(self.run_id, self.expected_state))


def close_eval_run(service: LibraryService, **values: Any) -> dict[str, Any]:
    return CloseEvalRun(**values).execute(service)


__all__ = ["CloseEvalRun", "close_eval_run"]
