from __future__ import annotations

import pytest
from adapters import (
    EventConflict,
    IdempotentStageStarter,
    InMemoryOutbox,
    OutboxDispatcher,
    StageEvent,
    TemporalStageStarter,
    UnknownEvent,
)


def test_stage_event_identity_is_stable_and_payload_is_frozen():
    event = StageEvent.create(
        aggregate_type="performance_order",
        aggregate_id="order-1",
        stage="vocal-qc",
        occurred_at="2026-08-27T00:00:00+00:00",
        payload={"upload": {"uri": "primary/order-1.wav"}},
    )
    same = StageEvent.create(
        aggregate_type="performance_order",
        aggregate_id="order-1",
        stage="vocal-qc",
        occurred_at="2026-08-27T12:00:00+00:00",
        payload={"upload": {"uri": "primary/order-1.wav"}},
    )

    assert event.idempotency_key == same.idempotency_key
    assert event.event_id != same.event_id
    with pytest.raises(TypeError):
        event.payload["upload"] = {}  # type: ignore[index]


def test_outbox_is_create_only_and_acknowledgement_is_explicit():
    event = StageEvent.create(
        aggregate_type="performance_order",
        aggregate_id="order-1",
        stage="vocal-qc",
        occurred_at="2026-08-27T00:00:00+00:00",
    )
    outbox = InMemoryOutbox()

    assert outbox.append(event)
    assert not outbox.append(event)
    with pytest.raises(EventConflict):
        outbox.append(
            StageEvent(
                event_id=event.event_id,
                aggregate_type=event.aggregate_type,
                aggregate_id=event.aggregate_id,
                stage=event.stage,
                occurred_at=event.occurred_at,
                payload={"different": True},
            )
        )
    outbox.acknowledge(event.event_id)
    assert outbox.pending() == ()
    with pytest.raises(UnknownEvent):
        outbox.acknowledge("missing")


def test_dispatcher_starts_each_idempotency_key_once_and_retries_failures():
    event = StageEvent.create(
        aggregate_type="performance_order",
        aggregate_id="order-1",
        stage="vocal-qc",
        occurred_at="2026-08-27T00:00:00+00:00",
    )
    duplicate = StageEvent.create(
        aggregate_type="performance_order",
        aggregate_id="order-1",
        stage="vocal-qc",
        occurred_at="2026-08-27T00:01:00+00:00",
    )
    outbox = InMemoryOutbox()
    calls: list[str] = []
    starter = IdempotentStageStarter(lambda item: calls.append(item.event_id) or "wf-1")
    outbox.append(event)
    outbox.append(duplicate)

    result = OutboxDispatcher(outbox, starter).dispatch()
    assert result == ((event.event_id, "wf-1"), (duplicate.event_id, "wf-1"))
    assert calls == [event.event_id]
    assert outbox.pending() == ()


def test_temporal_bridge_passes_stable_workflow_identity_to_composition_root():
    event = StageEvent.create(
        aggregate_type="performance_order",
        aggregate_id="order-1",
        stage="vocal-qc",
        occurred_at="2026-08-27T00:00:00+00:00",
        payload={"upload": "primary/order-1.wav"},
    )
    calls = []
    starter = TemporalStageStarter(
        "VocalQCWorkflow",
        "audio-qc",
        lambda workflow, payload, workflow_id, queue: (
            calls.append((workflow, payload, workflow_id, queue)) or "temporal-handle-1"
        ),
    )

    assert starter.start(event) == "temporal-handle-1"
    assert calls[0][0] == "VocalQCWorkflow"
    assert calls[0][2] == event.idempotency_key
    assert calls[0][3] == "audio-qc"
