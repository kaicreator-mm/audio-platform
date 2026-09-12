from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from adapters import StageEvent
from adapters.storage import (
    AggregateSnapshot,
    PostgresAggregateStore,
    PostgresArtifactStore,
    PostgresEventOutbox,
    RevisionConflict,
)
from media_core import ArtifactBlob


class ScriptedCursor:
    def __init__(self, handler: Callable[[str, tuple[Any, ...], ScriptedCursor], None]) -> None:
        self.handler = handler
        self.one: Any = None
        self.all: list[Any] = []
        self.rowcount = 1
        self.operations: list[tuple[str, tuple[Any, ...]]] = []

    def execute(self, operation: str, parameters: tuple[Any, ...] = ()) -> None:
        self.operations.append((operation, parameters))
        self.one = None
        self.all = []
        self.handler(operation, parameters, self)

    def fetchone(self) -> Any:
        value, self.one = self.one, None
        return value

    def fetchall(self) -> list[Any]:
        return self.all


class ScriptedConnection:
    def __init__(self, handler: Callable[[str, tuple[Any, ...], ScriptedCursor], None]) -> None:
        self.cursor_instance = ScriptedCursor(handler)
        self.commits = 0
        self.rollbacks = 0

    def cursor(self) -> ScriptedCursor:
        return self.cursor_instance

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


def _event_row() -> tuple[Any, ...]:
    return (
        "event-1",
        "performance_order",
        "order-1",
        "vocal-qc",
        "2026-08-27T00:00:00+00:00",
        "stage-idempotency:one",
        '{"upload":"primary/order-1.wav"}',
    )


def test_postgres_outbox_uses_returning_rows_and_acknowledges_after_publish():
    def handler(operation: str, _parameters: tuple[Any, ...], cursor: ScriptedCursor) -> None:
        if "INSERT INTO stage_outbox_events" in operation:
            cursor.one = ("event-1",)
        elif "published_at IS NULL" in operation:
            cursor.all = [_event_row()]
        elif "SET published_at" in operation:
            cursor.one = ("event-1",)
        elif "SELECT event_id FROM stage_outbox_events" in operation:
            cursor.one = ("event-1",)

    connection = ScriptedConnection(handler)
    outbox = PostgresEventOutbox(connection)
    event = outbox.pending()  # pending is safe on an empty database too
    assert event[0].event_id == "event-1"
    assert outbox.append(
        StageEvent.create(
            aggregate_type="performance_order",
            aggregate_id="order-1",
            stage="vocal-qc",
            occurred_at="2026-08-27T00:00:00+00:00",
            payload={"upload": "primary/order-1.wav"},
            event_id="new-event",
        )
    )
    outbox.acknowledge("event-1")
    assert connection.commits == 3


def test_postgres_aggregate_store_requires_monotonic_revisions_and_freezes_state():
    def handler(operation: str, _parameters: tuple[Any, ...], cursor: ScriptedCursor) -> None:
        if "SELECT revision" in operation:
            cursor.one = None

    connection = ScriptedConnection(handler)
    store = PostgresAggregateStore(connection)
    snapshot = AggregateSnapshot("performance_order", "order-1", 0, {"state": ["waiting"]})
    saved = store.save(snapshot)

    assert saved == snapshot
    with pytest.raises(TypeError):
        snapshot.state["state"] = []  # type: ignore[index]
    with pytest.raises(RevisionConflict):
        store.save(AggregateSnapshot("performance_order", "order-1", 2, {"state": []}))


def test_postgres_artifact_store_round_trips_the_cache_identity():
    blob = ArtifactBlob(
        id="artifact-1",
        type="music.artifact.mix",
        producer="meter",
        model_checkpoint="deterministic",
        preprocessing_version="v1",
        input_audio_hash="a" * 64,
        schema_version="1",
        payload_uri="s3://primary/artifact.json",
        payload_hash="b" * 64,
        parameters={"window": 400},
        created_at="2026-08-27T00:00:00+00:00",
    )
    row = (
        blob.id,
        blob.type,
        blob.producer,
        blob.model_checkpoint,
        blob.preprocessing_version,
        blob.input_audio_hash,
        blob.schema_version,
        blob.payload_uri,
        blob.payload_hash,
        '{"window":400}',
        blob.created_at,
    )

    def handler(operation: str, _parameters: tuple[Any, ...], cursor: ScriptedCursor) -> None:
        if "SELECT id, type, producer" in operation:
            cursor.one = row

    store = PostgresArtifactStore(ScriptedConnection(handler))
    stored = store.put(blob)

    assert stored.cache_key == blob.cache_key
    assert stored.parameters["window"] == 400
