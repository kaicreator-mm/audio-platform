"""Non-billable analysis recovery decision."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .job_states import JobStateError


def recover_analysis(repository: Any, job_id: str) -> Mapping[str, Any]:
    job = repository.get_job(job_id)
    if not job:
        raise KeyError(job_id)
    if job.get("kind") != "analysis.version":
        raise JobStateError("only analysis.version jobs can be recovered")
    if job.get("state") != "failed":
        raise JobStateError("only failed analysis jobs can be recovered")
    if int(job.get("attempt_count", 0)) >= int(job.get("max_attempts", 0)):
        raise JobStateError("analysis retry budget is exhausted")
    patch = {
        "cancel_requested": False,
        "error_code": None,
        "error_message": None,
        "progress": 0,
        "started_at": None,
        "finished_at": None,
        "heartbeat_at": None,
    }
    if hasattr(repository, "transition_job"):
        return repository.transition_job(
            job_id, expected_state="failed", next_state="queued", patch=patch
        )
    return repository.update_job(job_id, state="queued", **patch)


__all__ = ["recover_analysis"]
