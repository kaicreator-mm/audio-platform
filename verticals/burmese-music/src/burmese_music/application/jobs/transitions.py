"""Job progress and terminal-state orchestration.

The durable state transitions (claim -> running -> succeeded/failed/cancelled)
were previously LibraryService internals; they now live here as module
functions operating on the service object.  The database remains authoritative; any optional progress projection is best-effort only.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast

from ..errors import NotFound


def project_job_progress(service: Any, job_id: str, job: dict[str, Any] | Any) -> None:
    """Best-effort progress projection; durable database state always wins."""

    sink = service.progress_sink
    if sink is None:
        return
    try:
        progress = int(job.get("progress", 0))
        progress = max(0, min(100, progress))
        sink.set(
            job_id,
            state=str(job.get("state", "unknown")),
            progress=progress,
            heartbeat_at=(
                str(job["heartbeat_at"]) if job.get("heartbeat_at") is not None else None
            ),
        )
    except Exception:
        # A projection outage must never fail durable work.
        return


def finish_job(service: Any, job_id: str, *, next_state: str, **values: Any) -> dict[str, Any]:
    """Commit a terminal state without allowing a cancelled job to win."""

    current = service.repository.get_job(job_id)
    if current is None:
        raise NotFound("job was not found")
    if current.get("state") in {"succeeded", "cancelled", "failed"}:
        return dict(current)
    if current.get("cancel_requested"):
        next_state = "cancelled"
        values.pop("result", None)
        values["error_code"] = "cancelled"
        values["error_message"] = "job cancellation was requested before completion"
    transition = getattr(service.repository, "transition_job", None)
    if callable(transition):
        try:
            finished = cast(
                Mapping[str, Any],
                transition(
                    job_id,
                    expected_state="running",
                    next_state=next_state,
                    patch=values,
                ),
            )
        except RuntimeError:
            return dict(service.repository.get_job(job_id) or current)
    else:  # pragma: no cover - compatibility with stores without transitions
        finished = service.repository.update_job(job_id, state=next_state, **values)
    project_job_progress(service, job_id, finished)
    return dict(finished)


def heartbeat_job(service: Any, job_id: str, *, progress: int | None = None) -> Mapping[str, Any]:
    """Refresh a running worker lease, optionally recording real progress."""
    from ..errors import ApplicationConflict

    job = service.get_job(job_id)
    if job["state"] != "running":
        raise ApplicationConflict("only running jobs may heartbeat", code="state_conflict")
    if progress is not None and not 0 <= progress <= 100:
        raise ValueError("progress must be between 0 and 100")
    values: dict[str, Any] = {"heartbeat_at": _now_iso()}
    if progress is not None:
        values["progress"] = progress
    updated = service.repository.update_job(job_id, **values)
    project_job_progress(service, job_id, updated)
    return updated


def cancel_job(service: Any, job_id: str, reason: str) -> Mapping[str, Any]:
    from ..errors import ApplicationConflict

    job = service.get_job(job_id)
    if job["state"] in {"succeeded", "cancelled"}:
        raise ApplicationConflict("terminal job cannot be cancelled", code="state_conflict")
    if job["state"] == "running":
        # Running work observes this durable flag at its next safe
        # checkpoint.  Publishing cancellation immediately would allow a
        # still-running handler to write a successful result afterwards.
        updated = service.repository.update_job(
            job_id,
            cancel_requested=True,
            error_code="cancelled",
            error_message=reason,
        )
        project_job_progress(service, job_id, updated)
        return updated
    transition = getattr(service.repository, "transition_job", None)
    patch = {
        "progress": 100,
        "cancel_requested": True,
        "error_code": "cancelled",
        "error_message": reason,
        "finished_at": _now_iso(),
    }
    if callable(transition):
        try:
            return cast(
                Mapping[str, Any],
                transition(
                    job_id,
                    expected_state=str(job["state"]),
                    next_state="cancelled",
                    patch=patch,
                ),
            )
        except RuntimeError as exc:
            raise ApplicationConflict("job state changed", code="state_conflict") from exc
    updated = service.repository.update_job(job_id, state="cancelled", **patch)
    project_job_progress(service, job_id, updated)
    return updated


def retry_job(
    service: Any, job_id: str, reason: str, *, operator_id: str, correlation_id: str
) -> Mapping[str, Any]:
    from ..errors import ApplicationConflict

    _ = operator_id  # durable identity stays bound to the row
    job = service.get_job(job_id)
    if job["state"] != "failed":
        raise ApplicationConflict("only failed jobs may be retried", code="state_conflict")
    if job["attempt_count"] >= job["max_attempts"]:
        raise ApplicationConflict("retry budget is exhausted", code="state_conflict")
    patch = {
        "error": None,
        "error_code": None,
        "error_message": None,
        "cancel_requested": False,
        "progress": 0,
        "queued_at": None,
        "started_at": None,
        "finished_at": None,
        "heartbeat_at": None,
        "correlation_id": correlation_id,
    }
    transition = getattr(service.repository, "transition_job", None)
    if callable(transition):
        try:
            return cast(
                Mapping[str, Any],
                transition(job_id, expected_state="failed", next_state="queued", patch=patch),
            )
        except RuntimeError as exc:
            raise ApplicationConflict("job state changed", code="state_conflict") from exc
    return service.repository.update_job(job_id, state="queued", **patch)


def fail_job(service: Any, job_id: str, *, code: str, message: str) -> dict[str, Any]:
    """Record a worker failure without bypassing the durable claim transition."""

    job = service.get_job(job_id)
    if job.get("state") in {"succeeded", "cancelled", "failed"}:
        return dict(job)
    claim = getattr(service.repository, "claim_job", None)
    if callable(claim) and job.get("state") != "running":
        claimed = cast(Mapping[str, Any] | None, claim(job_id))
        if claimed is None:
            return dict(service.repository.get_job(job_id) or job)
    return finish_job(
        service,
        job_id,
        next_state="failed",
        progress=100,
        error_code=code,
        error_message=message,
        finished_at=_now_iso(),
    )


def _now_iso() -> str:
    from burmese_music.application.library import timestamp

    return timestamp()


__all__ = [
    "cancel_job",
    "fail_job",
    "finish_job",
    "heartbeat_job",
    "project_job_progress",
    "retry_job",
]
