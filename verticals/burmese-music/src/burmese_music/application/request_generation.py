"""Human-gated provider generation request."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .enqueue_generation import EnqueueGeneration
from .library import LibraryService


@dataclass(frozen=True, slots=True)
class RequestGeneration:
    operator_id: str
    song_id: str
    use_case: str
    provider_id: str
    model_id: str
    evidence_key: str
    parameters: dict[str, Any] = field(default_factory=dict)
    idempotency_key: str = ""
    correlation_id: str = "application"

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            EnqueueGeneration(
                operator_id=self.operator_id,
                song_id=self.song_id,
                use_case=self.use_case,
                provider_id=self.provider_id,
                model_id=self.model_id,
                evidence_key=self.evidence_key,
                parameters=self.parameters,
                idempotency_key=self.idempotency_key,
                correlation_id=self.correlation_id,
            ).execute(service)
        )


def request_generation(service: LibraryService, **values: Any) -> dict[str, Any]:
    return RequestGeneration(**values).execute(service)


__all__ = ["RequestGeneration", "request_generation"]
