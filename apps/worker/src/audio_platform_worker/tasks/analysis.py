"""Worker task wrapper for the local metadata analysis command."""

from __future__ import annotations

from typing import Any


def run_analysis(job_id: str, *, service: Any | None = None) -> Any:
    """Load the durable job by ID and execute the shared application service."""

    if service is not None:
        return service.run_analysis(job_id)
    from ..main import run_job

    return run_job(job_id)


__all__ = ["run_analysis"]
