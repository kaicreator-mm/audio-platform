"""Complete analysis through the shared worker/service seam."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class CompleteAnalysis:
    job_id: str
    expected_state: str = "running"
    operation_id: str | None = None
    input_roles: dict[str, str] = field(default_factory=dict)
    output_assets: tuple[dict[str, Any], ...] = ()
    artifacts: tuple[dict[str, Any], ...] = ()

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            service.complete_analysis(
                self.job_id,
                expected_state=self.expected_state,
                operation_id=self.operation_id,
                input_roles=self.input_roles,
                output_assets=self.output_assets,
                artifacts=self.artifacts,
            )
        )


def complete_analysis(service: LibraryService, **values: Any) -> dict[str, Any]:
    return CompleteAnalysis(**values).execute(service)


__all__ = ["CompleteAnalysis", "complete_analysis"]
