"""Worker task wrapper for the deliberately disabled provider-backed job."""

from __future__ import annotations

from typing import Any


def run_generation(job_id: str, *, service: Any | None = None) -> Any:
    """Fail closed without contacting a provider or publishing fake output."""

    if service is None:
        from ..main import run_job

        return run_job(job_id)
    return service.run_generation(job_id)


__all__ = ["run_generation"]
