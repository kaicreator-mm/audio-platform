"""Worker task wrapper for the durable harness replay job."""

from __future__ import annotations

from typing import Any


def run_replay(job_id: str, *, service: Any | None = None) -> Any:
    """Load the durable job by ID and execute the harness replay handler."""

    if service is not None:
        from ..harness_replay import run_harness_replay

        return run_harness_replay(service, job_id)
    from ..main import run_job

    return run_job(job_id)


__all__ = ["run_replay"]
