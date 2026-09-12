"""Provider-neutral short-stage workflow and outbox contracts.

ADR-0005 keeps long-lived business state in PostgreSQL and uses a workflow
engine only for short machine-scale stages.  This module owns the seam between
those two systems.  The in-memory implementations are deterministic reference
objects for tests; a production adapter can translate the same event into a
Temporal ``signal-with-start`` call without changing a domain model.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from threading import Lock
from typing import Any, Protocol

from media_core import FrozenMapping, content_hash, freeze_fields
from media_core.canonical_data import to_plain


def _identifier(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{name} must be a non-empty string without surrounding whitespace")
    return value


class EventConflict(ValueError):
    """The same durable event identity was used for different content."""


class UnknownEvent(KeyError):
    """An outbox operation referenced an event that was never appended."""


@dataclass(frozen=True, slots=True)
class StageEvent:
    """A durable request to run one short machine-scale stage."""

    event_id: str
    aggregate_type: str
    aggregate_id: str
    stage: str
    occurred_at: str
    payload: FrozenMapping | Mapping[str, Any] = field(default_factory=dict)
    idempotency_key: str | None = None

    def __post_init__(self) -> None:
        for name in ("event_id", "aggregate_type", "aggregate_id", "stage", "occurred_at"):
            _identifier(getattr(self, name), f"StageEvent.{name}")
        freeze_fields(self, "payload")
        expected = self.derived_idempotency_key
        if self.idempotency_key is None:
            object.__setattr__(self, "idempotency_key", expected)
        else:
            _identifier(self.idempotency_key, "StageEvent.idempotency_key")

    @classmethod
    def create(
        cls,
        *,
        aggregate_type: str,
        aggregate_id: str,
        stage: str,
        occurred_at: str,
        payload: Mapping[str, Any] | None = None,
        event_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> StageEvent:
        """Construct an event, deriving stable identities when omitted."""
        data = dict(payload or {})
        identity = {
            "schema": "apx.stage-event/v1",
            "aggregate_type": aggregate_type,
            "aggregate_id": aggregate_id,
            "stage": stage,
            "occurred_at": occurred_at,
            "payload": data,
        }
        derived = "stage-event:" + content_hash(identity)
        return cls(
            event_id=event_id or derived,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            stage=stage,
            occurred_at=occurred_at,
            payload=data,
            idempotency_key=idempotency_key,
        )

    @property
    def derived_idempotency_key(self) -> str:
        return "stage-idempotency:" + content_hash(
            {
                "schema": "apx.stage-idempotency/v1",
                "aggregate_type": self.aggregate_type,
                "aggregate_id": self.aggregate_id,
                "stage": self.stage,
                "payload": self.payload,
            }
        )

    def as_dict(self) -> dict[str, Any]:
        """Return a canonical-data-compatible payload for a queue client."""
        return {
            "schema": "apx.stage-event/v1",
            "event_id": self.event_id,
            "aggregate_type": self.aggregate_type,
            "aggregate_id": self.aggregate_id,
            "stage": self.stage,
            "occurred_at": self.occurred_at,
            "payload": to_plain(self.payload),
            "idempotency_key": self.idempotency_key,
        }


class EventOutbox(Protocol):
    def append(self, event: StageEvent) -> bool: ...

    def pending(self, limit: int | None = None) -> tuple[StageEvent, ...]: ...

    def acknowledge(self, event_id: str) -> None: ...


class StageWorkflowStarter(Protocol):
    def start(self, event: StageEvent) -> str: ...


TemporalStart = Callable[[str, Mapping[str, Any], str, str], str]


class TemporalStageStarter:
    """Composition-root bridge for a Temporal ``signal-with-start`` call.

    The Temporal SDK is asynchronous and its workflow callable type varies by
    deployment.  Keeping that SDK-specific await/serialization code in the
    composition root makes the adapter usable with a sync test double and
    keeps the domain-facing event contract stable. ``start_workflow`` receives
    ``(workflow_name, event_payload, workflow_id, task_queue)`` and must return
    a durable workflow handle.
    """

    def __init__(self, workflow_name: str, task_queue: str, start_workflow: TemporalStart) -> None:
        self._workflow_name = _identifier(workflow_name, "workflow_name")
        self._task_queue = _identifier(task_queue, "task_queue")
        self._start_workflow = start_workflow

    def start(self, event: StageEvent) -> str:
        if not isinstance(event, StageEvent):
            raise TypeError("workflow starter accepts StageEvent records")
        key = event.idempotency_key
        assert key is not None
        handle = self._start_workflow(
            self._workflow_name,
            event.as_dict(),
            key,
            self._task_queue,
        )
        return _identifier(handle, "workflow handle")


class InMemoryOutbox:
    """Reference outbox with create-only event rows and explicit acknowledgement."""

    def __init__(self) -> None:
        self._events: dict[str, StageEvent] = {}
        self._acknowledged: set[str] = set()

    def append(self, event: StageEvent) -> bool:
        if not isinstance(event, StageEvent):
            raise TypeError("outbox accepts StageEvent records")
        existing = self._events.get(event.event_id)
        if existing is not None:
            if existing != event:
                raise EventConflict(f"event {event.event_id!r} already contains different content")
            return False
        self._events[event.event_id] = event
        return True

    def pending(self, limit: int | None = None) -> tuple[StageEvent, ...]:
        if limit is not None and limit < 1:
            raise ValueError("pending limit must be positive")
        events = tuple(
            event
            for event_id, event in sorted(self._events.items())
            if event_id not in self._acknowledged
        )
        return events if limit is None else events[:limit]

    def acknowledge(self, event_id: str) -> None:
        if event_id not in self._events:
            raise UnknownEvent(event_id)
        self._acknowledged.add(event_id)


class IdempotentStageStarter:
    """Start a short workflow at most once for each event idempotency key."""

    def __init__(self, start_fn: Callable[[StageEvent], str]) -> None:
        self._start_fn = start_fn
        self._started: dict[str, tuple[StageEvent, str]] = {}
        self._lock = Lock()

    def start(self, event: StageEvent) -> str:
        if not isinstance(event, StageEvent):
            raise TypeError("workflow starter accepts StageEvent records")
        key = event.idempotency_key
        assert key is not None
        with self._lock:
            prior = self._started.get(key)
            if prior is not None:
                previous_event, handle = prior
                if previous_event.derived_idempotency_key != event.derived_idempotency_key:
                    raise EventConflict(f"idempotency key {key!r} was reused for different content")
                return handle
            handle = self._start_fn(event)
            _identifier(handle, "workflow handle")
            self._started[key] = (event, handle)
            return handle

    def started(self) -> tuple[tuple[str, str], ...]:
        with self._lock:
            return tuple((key, value[1]) for key, value in sorted(self._started.items()))


class OutboxDispatcher:
    """Publish pending events and acknowledge only after a successful start."""

    def __init__(self, outbox: EventOutbox, starter: StageWorkflowStarter) -> None:
        self._outbox = outbox
        self._starter = starter

    def dispatch(self, limit: int | None = None) -> tuple[tuple[str, str], ...]:
        started: list[tuple[str, str]] = []
        for event in self._outbox.pending(limit):
            handle = self._starter.start(event)
            self._outbox.acknowledge(event.event_id)
            started.append((event.event_id, handle))
        return tuple(started)


def dispatch_all(
    outbox: EventOutbox, starter: StageWorkflowStarter, events: Iterable[StageEvent]
) -> tuple[tuple[str, str], ...]:
    """Append a batch and dispatch it; useful for small adapter smoke tests."""
    for event in events:
        outbox.append(event)
    return OutboxDispatcher(outbox, starter).dispatch()
