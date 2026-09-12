"""Recover durable database-backed jobs after process loss."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, cast


def reconcile_jobs(
    repository: Any,
    *,
    now: datetime | None = None,
    lease_seconds: int = 1200,
    limit: int = 1000,
) -> tuple[dict[str, Any], ...]:
    """Requeue stale running jobs while retry budget remains.

    The database is the only job authority. A worker that disappears leaves a
    running row with an old heartbeat; recovery either requeues it or fails it
    once the durable retry budget is exhausted.
    """

    if lease_seconds <= 0:
        raise ValueError("lease_seconds must be positive")
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        current = current.replace(tzinfo=UTC)
    cutoff = current.astimezone(UTC) - timedelta(seconds=lease_seconds)
    finder = getattr(repository, "list_stale_running_jobs", None)
    if callable(finder):
        candidates: Sequence[Mapping[str, Any]] = cast(
            Sequence[Mapping[str, Any]],
            finder(cutoff=cutoff.astimezone(UTC).isoformat(), limit=limit),
        )
    else:  # pragma: no cover - compatibility adapter
        loaded, _ = repository.list_jobs(limit=limit)
        candidates = tuple(
            job
            for job in loaded
            if job.get("state") == "running"
            and (heartbeat := _parse_timestamp(job.get("heartbeat_at"))) is not None
            and heartbeat <= cutoff
        )

    repaired: list[dict[str, Any]] = []
    for job in candidates:
        attempts = int(job.get("attempt_count", 0))
        max_attempts = int(job.get("max_attempts", 1))
        if attempts < max_attempts:
            update = _transition(
                repository,
                job,
                "queued",
                {
                    "error_code": "worker_lost",
                    "error_message": "worker heartbeat lease expired; queued for retry",
                    "started_at": None,
                    "heartbeat_at": None,
                    "queued_at": current.astimezone(UTC).isoformat(),
                },
            )
        else:
            update = _transition(
                repository,
                job,
                "failed",
                {
                    "error_code": "worker_lost",
                    "error_message": "worker heartbeat lease expired and retry budget is exhausted",
                    "finished_at": current.astimezone(UTC).isoformat(),
                    "heartbeat_at": None,
                },
            )
        repaired.append(dict(update))
    return tuple(repaired)


def _transition(
    repository: Any,
    job: Mapping[str, Any],
    next_state: str,
    patch: Mapping[str, Any],
) -> Mapping[str, Any]:
    transition = getattr(repository, "transition_job", None)
    if callable(transition):
        try:
            return cast(
                Mapping[str, Any],
                transition(
                    job["id"],
                    expected_state=str(job.get("state")),
                    next_state=next_state,
                    patch=patch,
                ),
            )
        except RuntimeError:
            current = repository.get_job(job["id"])
            return current if isinstance(current, Mapping) else job
    current = repository.update_job(job["id"], state=next_state, **dict(patch))
    return current if isinstance(current, Mapping) else job


def _parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


__all__ = ["reconcile_jobs"]
