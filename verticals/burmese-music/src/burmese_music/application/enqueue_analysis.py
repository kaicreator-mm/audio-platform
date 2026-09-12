"""Application-facing command for creating an analysis job."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .job_states import max_attempts_for, queue_for


def enqueue_analysis(
    repository: Any,
    *,
    operator_id: str,
    song_id: str,
    input_version_id: str,
    analyzer_kind: str = "media.metadata",
    parameters: Mapping[str, Any] | None = None,
    idempotency_key: str,
    correlation_id: str,
) -> Mapping[str, Any]:
    """Persist an analysis job before any queue publish is attempted."""

    return repository.create_job(
        kind="analysis.version",
        queue=queue_for("analysis.version"),
        payload={
            "song_id": song_id,
            "input_version_id": input_version_id,
            "analyzer_kind": analyzer_kind,
            "parameters": dict(parameters or {}),
        },
        requested_by=operator_id,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
        max_attempts=max_attempts_for("analysis.version"),
    )


__all__ = ["enqueue_analysis"]
