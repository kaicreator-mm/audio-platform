"""Queue a local, factual media analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class RequestAnalysis:
    operator_id: str
    song_id: str
    input_version_id: str
    analyzer_kind: str
    parameters: dict[str, Any] = field(default_factory=dict)
    idempotency_key: str = ""
    correlation_id: str = "application"

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            service.request_analysis(
                song_id=self.song_id,
                input_version_id=self.input_version_id,
                analyzer_kind=self.analyzer_kind,
                parameters=self.parameters,
                operator_id=self.operator_id,
                idempotency_key=self.idempotency_key,
                correlation_id=self.correlation_id,
            )
        )


def request_analysis(service: LibraryService, **values: Any) -> dict[str, Any]:
    return RequestAnalysis(**values).execute(service)


__all__ = ["RequestAnalysis", "request_analysis"]
