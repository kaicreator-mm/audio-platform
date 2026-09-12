"""Human-gated generation enqueue command; no provider is called here."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .job_states import max_attempts_for, queue_for


@dataclass(frozen=True, slots=True)
class EnqueueGeneration:
    """Command object for the gated generation queue."""

    operator_id: str
    song_id: str
    use_case: str
    provider_id: str
    model_id: str
    evidence_key: str
    parameters: dict[str, Any] = field(default_factory=dict)
    idempotency_key: str = ""
    correlation_id: str = "application"

    def execute(self, service: Any) -> Mapping[str, Any]:
        return enqueue_generation(
            service.repository if hasattr(service, "repository") else service,
            operator_id=self.operator_id,
            song_id=self.song_id,
            use_case=self.use_case,
            provider_id=self.provider_id,
            model_id=self.model_id,
            evidence_key=self.evidence_key,
            parameters=self.parameters,
            idempotency_key=self.idempotency_key,
            correlation_id=self.correlation_id,
            gates_enabled=bool(getattr(service, "human_gates_enabled", False)),
        )


def enqueue_generation(
    repository: Any,
    *,
    operator_id: str,
    song_id: str,
    use_case: str,
    provider_id: str,
    model_id: str,
    evidence_key: str,
    parameters: Mapping[str, Any] | None,
    idempotency_key: str,
    correlation_id: str,
    gates_enabled: bool = False,
) -> Mapping[str, Any]:
    if not gates_enabled:
        raise PermissionError("generation human/provider gates are not enabled")
    if not all(
        isinstance(value, str) and value.strip()
        for value in (use_case, provider_id, model_id, evidence_key)
    ):
        raise ValueError("generation binding fields must be non-empty")
    return repository.create_job(
        kind="voice.generate",
        queue=queue_for("voice.generate"),
        payload={
            "song_id": song_id,
            "use_case": use_case,
            "provider_id": provider_id,
            "model_id": model_id,
            "evidence_key": evidence_key,
            "parameters": dict(parameters or {}),
        },
        requested_by=operator_id,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        max_attempts=max_attempts_for("voice.generate"),
    )


__all__ = ["EnqueueGeneration", "enqueue_generation"]
