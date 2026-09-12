"""Cooperative cancellation command for local analysis jobs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .job_states import JobStateError


def cancel_analysis(repository: Any, job_id: str, *, reason: str) -> Mapping[str, Any]:
    job = repository.get_job(job_id)
    if not job:
        raise KeyError(job_id)
    if job.get("kind") != "analysis.version":
        raise JobStateError("only analysis.version jobs can be cancelled by this command")
    if job.get("state") in {"succeeded", "cancelled"}:
        raise JobStateError("terminal job cannot be cancelled")
    if hasattr(repository, "transition_job"):
        return repository.transition_job(
            job_id,
            expected_state=str(job["state"]),
            next_state="cancelled",
            patch={
                "cancel_requested": True,
                "error_code": "cancelled",
                "error_message": reason,
                "progress": 100,
            },
        )
    return repository.update_job(
        job_id,
        state="cancelled",
        cancel_requested=True,
        error_code="cancelled",
        error_message=reason,
        progress=100,
    )


__all__ = ["cancel_analysis"]
