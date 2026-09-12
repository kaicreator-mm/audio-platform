"""Pure durable-job state machine shared by API and worker adapters."""

from __future__ import annotations

from collections.abc import Mapping

JOB_KINDS: Mapping[str, tuple[str, int]] = {
    "analysis.version": ("analysis", 3),
    "voice.generate": ("generation", 1),
    # The library scan/canonicalize jobs predate the strict HCD-04 contract;
    # they remain local maintenance jobs during the compatibility period.
    "audio.canonicalize": ("cpu-long", 2),
    "library.scan": ("analysis", 1),
}
STATES = frozenset({"created", "queued", "running", "succeeded", "failed", "cancelled"})
TERMINAL_STATES = frozenset({"succeeded", "cancelled"})
TRANSITIONS = {
    "created": frozenset({"queued"}),
    "queued": frozenset({"running", "cancelled"}),
    # Recovery may requeue an interrupted local attempt after its lease
    # expires; ordinary workers still only complete/fail/cancel from running.
    "running": frozenset({"queued", "succeeded", "failed", "cancelled"}),
    "failed": frozenset({"queued"}),
    "succeeded": frozenset(),
    "cancelled": frozenset(),
}


class JobStateError(ValueError):
    """Base error for an invalid durable job transition."""

    code = "invalid_transition"


class InvalidJobKind(JobStateError):
    code = "invalid_job_kind"


def queue_for(kind: str) -> str:
    try:
        return JOB_KINDS[kind][0]
    except KeyError as exc:
        raise InvalidJobKind(f"unsupported job kind: {kind}") from exc


def max_attempts_for(kind: str) -> int:
    try:
        return JOB_KINDS[kind][1]
    except KeyError as exc:
        raise InvalidJobKind(f"unsupported job kind: {kind}") from exc


def validate_job_definition(kind: str, queue: str, max_attempts: int) -> None:
    """Validate kind/queue/retry policy at the persistence boundary."""

    expected_queue = queue_for(kind)
    if queue != expected_queue:
        raise JobStateError(f"job kind {kind} must use queue {expected_queue}")
    if max_attempts < 1 or max_attempts > max_attempts_for(kind):
        raise JobStateError(f"job kind {kind} has an invalid retry budget")


def can_transition(current: str, next_state: str) -> bool:
    if current not in STATES or next_state not in STATES:
        return False
    if current == next_state:
        return True
    return next_state in TRANSITIONS[current]


def transition(current: str, next_state: str, *, cancel_requested: bool = False) -> str:
    """Validate and return ``next_state`` without performing I/O."""

    if not can_transition(current, next_state):
        raise JobStateError(f"cannot transition job from {current} to {next_state}")
    if current == "running" and next_state == "succeeded" and cancel_requested:
        raise JobStateError("cancelled running jobs cannot publish success")
    return next_state


__all__ = [
    "JOB_KINDS",
    "STATES",
    "TERMINAL_STATES",
    "InvalidJobKind",
    "JobStateError",
    "can_transition",
    "max_attempts_for",
    "queue_for",
    "transition",
    "validate_job_definition",
]
