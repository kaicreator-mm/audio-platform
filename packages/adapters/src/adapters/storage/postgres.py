"""PostgreSQL adapters for the Phase 2 append-only foundation.

The repository deliberately uses a tiny DB-API protocol instead of importing a
driver.  The application composition root can inject ``psycopg`` (or a test
double), while the SQL remains the single place that enforces the migration's
unique keys and immutable triggers.  Callers must use the canonical-data
encoder for JSON values before they cross this boundary.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Protocol

from media_core import ArtifactBlob, FrozenMapping, content_hash, freeze_fields
from media_core.canonical_data import canonical_json_bytes

from ..quota import (
    QuotaError,
    QuotaExceeded,
    QuotaLedger,
    QuotaNotConfigured,
    QuotaReservation,
    QuotaSnapshot,
    ReservationConflict,
    ReservationNotFound,
    ReservationState,
)
from ..workflows import EventConflict, EventOutbox, StageEvent, UnknownEvent


class Cursor(Protocol):
    def execute(self, operation: str, parameters: Sequence[Any] = ()) -> Any: ...

    def fetchone(self) -> Any: ...

    def fetchall(self) -> Any: ...


class Connection(Protocol):
    def cursor(self) -> Cursor: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


@contextmanager
def _transaction(connection: Connection) -> Iterator[Cursor]:
    cursor = connection.cursor()
    try:
        yield cursor
    except Exception:
        connection.rollback()
        raise
    else:
        connection.commit()
    finally:
        close = getattr(cursor, "close", None)
        if callable(close):
            close()


def _json_parameter(value: Any) -> str:
    return canonical_json_bytes(value).decode("utf-8")


def _json_mapping(value: Any, name: str) -> Mapping[str, Any]:
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be a JSON object")
    return value


def _timestamp(value: Any) -> str:
    if isinstance(value, (datetime, date)):
        if isinstance(value, datetime) and value.tzinfo is not None:
            return value.astimezone(UTC).isoformat()
        return value.isoformat()
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    if not isinstance(value, str):
        raise ValueError("database timestamp must be an ISO string or datetime")
    return value


def _text(value: Any, name: str) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    if not isinstance(value, str):
        raise ValueError(f"database {name} must be text")
    return value


def _row_to_event(row: Sequence[Any]) -> StageEvent:
    if len(row) != 7:
        raise ValueError("stage_outbox_events row has an unexpected shape")
    event_id, aggregate_type, aggregate_id, stage, occurred_at, idempotency_key, payload = row
    return StageEvent(
        event_id=_text(event_id, "event_id"),
        aggregate_type=_text(aggregate_type, "aggregate_type"),
        aggregate_id=_text(aggregate_id, "aggregate_id"),
        stage=_text(stage, "stage"),
        occurred_at=_timestamp(occurred_at),
        idempotency_key=_text(idempotency_key, "idempotency_key"),
        payload=dict(_json_mapping(payload, "stage event payload")),
    )


_EVENT_COLUMNS = (
    "event_id, aggregate_type, aggregate_id, stage, occurred_at, idempotency_key, payload_json"
)


class PostgresEventOutbox(EventOutbox):
    """Transactional outbox backed by ``stage_outbox_events``."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def append(self, event: StageEvent) -> bool:
        if not isinstance(event, StageEvent):
            raise TypeError("outbox accepts StageEvent records")
        with _transaction(self._connection) as cursor:
            cursor.execute(
                f"""
                INSERT INTO stage_outbox_events
                    ({_EVENT_COLUMNS})
                VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT DO NOTHING
                RETURNING event_id
                """,
                (
                    event.event_id,
                    event.aggregate_type,
                    event.aggregate_id,
                    event.stage,
                    event.occurred_at,
                    event.idempotency_key,
                    _json_parameter(event.payload),
                ),
            )
            if cursor.fetchone() is not None:
                return True

            cursor.execute(
                f"SELECT {_EVENT_COLUMNS} FROM stage_outbox_events WHERE event_id = %s",
                (event.event_id,),
            )
            row = cursor.fetchone()
            if row is None:
                cursor.execute(
                    f"SELECT {_EVENT_COLUMNS} FROM stage_outbox_events WHERE idempotency_key = %s",
                    (event.idempotency_key,),
                )
                row = cursor.fetchone()
            if row is None:
                raise RuntimeError("outbox insert conflicted but the existing row was not readable")
            existing = _row_to_event(row)
            if existing.event_id == event.event_id:
                if existing.as_dict() != event.as_dict():
                    raise EventConflict(
                        f"event {event.event_id!r} already contains different content"
                    )
                return False
            if existing.derived_idempotency_key != event.derived_idempotency_key:
                raise EventConflict(
                    f"idempotency key {event.idempotency_key!r} was reused for different content"
                )
            return False

    def pending(self, limit: int | None = None) -> tuple[StageEvent, ...]:
        if limit is not None and limit < 1:
            raise ValueError("pending limit must be positive")
        with _transaction(self._connection) as cursor:
            sql = (
                f"SELECT {_EVENT_COLUMNS} FROM stage_outbox_events "
                "WHERE published_at IS NULL ORDER BY occurred_at, event_id"
            )
            parameters: tuple[Any, ...] = ()
            if limit is not None:
                sql += " LIMIT %s"
                parameters = (limit,)
            cursor.execute(sql, parameters)
            return tuple(_row_to_event(row) for row in cursor.fetchall())

    def acknowledge(self, event_id: str) -> None:
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                UPDATE stage_outbox_events
                SET published_at = now(), attempt_count = attempt_count + 1
                WHERE event_id = %s AND published_at IS NULL
                RETURNING event_id
                """,
                (event_id,),
            )
            if cursor.fetchone() is not None:
                return
            cursor.execute(
                "SELECT event_id FROM stage_outbox_events WHERE event_id = %s",
                (event_id,),
            )
            if cursor.fetchone() is None:
                raise UnknownEvent(event_id)


class RevisionConflict(RuntimeError):
    """An aggregate write was based on a stale revision."""


@dataclass(frozen=True, slots=True)
class AggregateSnapshot:
    aggregate_type: str
    aggregate_id: str
    revision: int
    state: FrozenMapping | Mapping[str, Any]

    def __post_init__(self) -> None:
        for name in ("aggregate_type", "aggregate_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(
                    f"{name} must be a non-empty string without surrounding whitespace"
                )
        freeze_fields(self, "state")


class PostgresAggregateStore:
    """Optimistic-concurrency repository for generic long-lived aggregate state."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def load(self, aggregate_type: str, aggregate_id: str) -> AggregateSnapshot | None:
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                SELECT aggregate_type, aggregate_id, revision, state_json
                FROM domain_aggregates
                WHERE aggregate_type = %s AND aggregate_id = %s
                """,
                (aggregate_type, aggregate_id),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            return AggregateSnapshot(
                aggregate_type=_text(row[0], "aggregate type"),
                aggregate_id=_text(row[1], "aggregate id"),
                revision=int(row[2]),
                state=_json_mapping(row[3], "aggregate state"),
            )

    def save(self, snapshot: AggregateSnapshot) -> AggregateSnapshot:
        if snapshot.revision < 0:
            raise ValueError("aggregate revision must be non-negative")
        _json_parameter(snapshot.state)
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                SELECT revision FROM domain_aggregates
                WHERE aggregate_type = %s AND aggregate_id = %s
                FOR UPDATE
                """,
                (snapshot.aggregate_type, snapshot.aggregate_id),
            )
            row = cursor.fetchone()
            if row is None:
                if snapshot.revision != 0:
                    raise RevisionConflict("a new aggregate must start at revision 0")
                cursor.execute(
                    """
                    INSERT INTO domain_aggregates
                        (aggregate_type, aggregate_id, revision, state_json)
                    VALUES (%s, %s, %s, %s::jsonb)
                    """,
                    (
                        snapshot.aggregate_type,
                        snapshot.aggregate_id,
                        snapshot.revision,
                        _json_parameter(snapshot.state),
                    ),
                )
                return snapshot
            current = int(row[0])
            if snapshot.revision != current + 1:
                raise RevisionConflict(
                    f"{snapshot.aggregate_type}/{snapshot.aggregate_id} is at revision {current}; "
                    f"received {snapshot.revision}"
                )
            cursor.execute(
                """
                UPDATE domain_aggregates
                SET revision = %s, state_json = %s::jsonb, updated_at = now()
                WHERE aggregate_type = %s AND aggregate_id = %s AND revision = %s
                """,
                (
                    snapshot.revision,
                    _json_parameter(snapshot.state),
                    snapshot.aggregate_type,
                    snapshot.aggregate_id,
                    current,
                ),
            )
            if getattr(cursor, "rowcount", 1) != 1:
                raise RevisionConflict("aggregate changed while it was being saved")
            return snapshot


_ARTIFACT_COLUMNS = (
    "id, type, producer, model_checkpoint, preprocessing_version, input_audio_hash, "
    "schema_version, payload_uri, payload_hash, parameters_json, created_at"
)
_ARTIFACT_INSERT_COLUMNS = (
    "id, cache_key, type, producer, model_checkpoint, preprocessing_version, input_audio_hash, "
    "schema_version, payload_uri, payload_hash, parameters_json, created_at"
)


def _row_to_artifact(row: Sequence[Any]) -> ArtifactBlob:
    if len(row) != 11:
        raise ValueError("artifact_blobs row has an unexpected shape")
    return ArtifactBlob(
        id=_text(row[0], "artifact id"),
        type=_text(row[1], "artifact type"),
        producer=_text(row[2], "artifact producer"),
        model_checkpoint=_text(row[3], "model checkpoint"),
        preprocessing_version=_text(row[4], "preprocessing version"),
        input_audio_hash=_text(row[5], "input audio hash"),
        schema_version=_text(row[6], "schema version"),
        payload_uri=_text(row[7], "payload uri"),
        payload_hash=_text(row[8], "payload hash"),
        parameters=dict(_json_mapping(row[9], "artifact parameters")),
        created_at=_timestamp(row[10]),
    )


class PostgresArtifactStore:
    """Durable counterpart of ``media_core.ArtifactStore``."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def put(self, blob: ArtifactBlob, version_id: str | None = None) -> ArtifactBlob:
        if not isinstance(blob, ArtifactBlob):
            raise TypeError("artifact store accepts ArtifactBlob records")
        with _transaction(self._connection) as cursor:
            cursor.execute(
                f"""
                INSERT INTO artifact_blobs
                    ({_ARTIFACT_INSERT_COLUMNS})
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, COALESCE(%s, now()))
                ON CONFLICT (cache_key) DO NOTHING
                """,
                (
                    blob.id,
                    blob.cache_key,
                    blob.type,
                    blob.producer,
                    blob.model_checkpoint,
                    blob.preprocessing_version,
                    blob.input_audio_hash,
                    blob.schema_version,
                    blob.payload_uri,
                    blob.payload_hash,
                    _json_parameter(blob.parameters),
                    blob.created_at,
                ),
            )
            stored = self._get_by_key_cursor(cursor, blob.cache_key)
            if stored is None:
                raise RuntimeError("artifact insert completed without a readable row")
            if version_id is not None:
                self._link_cursor(cursor, version_id, stored)
            return stored

    def link(self, version_id: str, blob: ArtifactBlob) -> None:
        if not isinstance(blob, ArtifactBlob):
            raise TypeError("artifact store accepts ArtifactBlob records")
        with _transaction(self._connection) as cursor:
            self._link_cursor(cursor, version_id, blob)

    def get_by_key(self, cache_key: str) -> ArtifactBlob | None:
        with _transaction(self._connection) as cursor:
            return self._get_by_key_cursor(cursor, cache_key)

    def for_version(self, version_id: str, type_: str | None = None) -> list[ArtifactBlob]:
        with _transaction(self._connection) as cursor:
            sql = (
                f"SELECT {_ARTIFACT_COLUMNS} FROM artifact_blobs b "
                "JOIN version_artifacts va ON va.artifact_id = b.id "
                "WHERE va.version_id = %s"
            )
            parameters: tuple[Any, ...] = (version_id,)
            if type_ is not None:
                sql += " AND va.type = %s"
                parameters += (type_,)
            sql += " ORDER BY b.id"
            cursor.execute(sql, parameters)
            return [_row_to_artifact(row) for row in cursor.fetchall()]

    def has(self, version_id: str, type_: str) -> bool:
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                SELECT 1 FROM version_artifacts
                WHERE version_id = %s AND type = %s
                LIMIT 1
                """,
                (version_id, type_),
            )
            return cursor.fetchone() is not None

    @staticmethod
    def _get_by_key_cursor(cursor: Cursor, cache_key: str) -> ArtifactBlob | None:
        cursor.execute(
            f"SELECT {_ARTIFACT_COLUMNS} FROM artifact_blobs WHERE cache_key = %s",
            (cache_key,),
        )
        row = cursor.fetchone()
        return None if row is None else _row_to_artifact(row)

    @staticmethod
    def _link_cursor(cursor: Cursor, version_id: str, blob: ArtifactBlob) -> None:
        cursor.execute(
            """
            INSERT INTO version_artifacts(version_id, artifact_id, type)
            VALUES (%s, %s, %s)
            ON CONFLICT (version_id, artifact_id) DO NOTHING
            """,
            (version_id, blob.id, blob.type),
        )


class PostgresQuotaLedger(QuotaLedger):
    """Transactional quota reservations backed by ``quota_buckets``."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def configure(self, tenant_id: str, resource: str, limit: int) -> QuotaSnapshot:
        tenant_id = _quota_id(tenant_id, "tenant_id")
        resource = _quota_id(resource, "resource")
        _quota_limit(limit)
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                INSERT INTO quota_buckets(tenant_id, resource, limit_units)
                VALUES (%s, %s, %s)
                ON CONFLICT (tenant_id, resource) DO UPDATE
                SET limit_units = EXCLUDED.limit_units, updated_at = now()
                WHERE quota_buckets.used_units + quota_buckets.reserved_units
                    <= EXCLUDED.limit_units
                RETURNING tenant_id, resource, limit_units, used_units, reserved_units
                """,
                (tenant_id, resource, limit),
            )
            row = cursor.fetchone()
            if row is None:
                raise QuotaError("new quota limit is below current usage and reservations")
            return _row_to_quota_snapshot(row)

    def snapshot(self, tenant_id: str, resource: str) -> QuotaSnapshot:
        tenant_id = _quota_id(tenant_id, "tenant_id")
        resource = _quota_id(resource, "resource")
        with _transaction(self._connection) as cursor:
            return self._snapshot_cursor(cursor, tenant_id, resource)

    def get_reservation(self, reservation_id: str) -> QuotaReservation:
        reservation_id = _quota_id(reservation_id, "reservation_id")
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                SELECT id, operation_id, tenant_id, resource, amount, state
                FROM quota_reservations
                WHERE id = %s
                """,
                (reservation_id,),
            )
            row = cursor.fetchone()
            if row is None:
                raise ReservationNotFound(reservation_id)
            return _row_to_quota_reservation(row)

    def reserve(
        self, tenant_id: str, resource: str, operation_id: str, amount: int
    ) -> QuotaReservation:
        tenant_id = _quota_id(tenant_id, "tenant_id")
        resource = _quota_id(resource, "resource")
        operation_id = _quota_id(operation_id, "operation_id")
        _quota_amount(amount)
        reservation_id = "quota-reservation:" + content_hash(
            {
                "schema": "apx.quota-reservation/v1",
                "operation_id": operation_id,
                "tenant_id": tenant_id,
                "resource": resource,
            }
        )
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                SELECT id, operation_id, tenant_id, resource, amount, state
                FROM quota_reservations
                WHERE operation_id = %s
                FOR UPDATE
                """,
                (operation_id,),
            )
            row = cursor.fetchone()
            if row is not None:
                prior = _row_to_quota_reservation(row)
                if (
                    prior.tenant_id != tenant_id
                    or prior.resource != resource
                    or prior.amount != amount
                ):
                    raise ReservationConflict(
                        f"operation {operation_id!r} was reused with different quota content"
                    )
                return prior

            snapshot = self._snapshot_cursor(cursor, tenant_id, resource, for_update=True)
            if amount > snapshot.available:
                raise QuotaExceeded(
                    f"{tenant_id}/{resource} has {snapshot.available} units available; "
                    f"requested {amount}"
                )
            reservation = QuotaReservation(
                reservation_id,
                operation_id,
                tenant_id,
                resource,
                amount,
            )
            cursor.execute(
                """
                INSERT INTO quota_reservations(id, operation_id, tenant_id, resource, amount, state)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    reservation.id,
                    reservation.operation_id,
                    reservation.tenant_id,
                    reservation.resource,
                    reservation.amount,
                    reservation.state.value,
                ),
            )
            cursor.execute(
                """
                UPDATE quota_buckets
                SET reserved_units = reserved_units + %s, updated_at = now()
                WHERE tenant_id = %s AND resource = %s
                """,
                (amount, tenant_id, resource),
            )
            return reservation

    def commit(self, reservation_id: str) -> QuotaReservation:
        return self._finish(reservation_id, ReservationState.COMMITTED)

    def release(self, reservation_id: str) -> QuotaReservation:
        return self._finish(reservation_id, ReservationState.RELEASED)

    def _finish(self, reservation_id: str, state: ReservationState) -> QuotaReservation:
        reservation_id = _quota_id(reservation_id, "reservation_id")
        with _transaction(self._connection) as cursor:
            cursor.execute(
                """
                SELECT id, operation_id, tenant_id, resource, amount, state
                FROM quota_reservations
                WHERE id = %s
                FOR UPDATE
                """,
                (reservation_id,),
            )
            row = cursor.fetchone()
            if row is None:
                raise ReservationNotFound(reservation_id)
            prior = _row_to_quota_reservation(row)
            if prior.state is state:
                return prior
            if prior.state is not ReservationState.RESERVED:
                raise ReservationConflict(
                    f"reservation {reservation_id!r} is already {prior.state.value}"
                )
            self._snapshot_cursor(cursor, prior.tenant_id, prior.resource, for_update=True)
            if state is ReservationState.COMMITTED:
                cursor.execute(
                    """
                    UPDATE quota_buckets
                    SET reserved_units = reserved_units - %s,
                        used_units = used_units + %s,
                        updated_at = now()
                    WHERE tenant_id = %s AND resource = %s
                    """,
                    (prior.amount, prior.amount, prior.tenant_id, prior.resource),
                )
            else:
                cursor.execute(
                    """
                    UPDATE quota_buckets
                    SET reserved_units = reserved_units - %s, updated_at = now()
                    WHERE tenant_id = %s AND resource = %s
                    """,
                    (prior.amount, prior.tenant_id, prior.resource),
                )
            cursor.execute(
                """
                UPDATE quota_reservations
                SET state = %s, updated_at = now()
                WHERE id = %s
                """,
                (state.value, reservation_id),
            )
            return QuotaReservation(
                prior.id,
                prior.operation_id,
                prior.tenant_id,
                prior.resource,
                prior.amount,
                state,
            )

    @staticmethod
    def _snapshot_cursor(
        cursor: Cursor, tenant_id: str, resource: str, *, for_update: bool = False
    ) -> QuotaSnapshot:
        sql = """
            SELECT tenant_id, resource, limit_units, used_units, reserved_units
            FROM quota_buckets
            WHERE tenant_id = %s AND resource = %s
        """
        if for_update:
            sql += " FOR UPDATE"
        cursor.execute(sql, (tenant_id, resource))
        row = cursor.fetchone()
        if row is None:
            raise QuotaNotConfigured(f"no quota configured for {tenant_id}/{resource}")
        return _row_to_quota_snapshot(row)


def _row_to_quota_snapshot(row: Sequence[Any]) -> QuotaSnapshot:
    if len(row) != 5:
        raise ValueError("quota_buckets row has an unexpected shape")
    return QuotaSnapshot(
        tenant_id=_text(row[0], "tenant id"),
        resource=_text(row[1], "resource"),
        limit=int(row[2]),
        used=int(row[3]),
        reserved=int(row[4]),
    )


def _row_to_quota_reservation(row: Sequence[Any]) -> QuotaReservation:
    if len(row) != 6:
        raise ValueError("quota_reservations row has an unexpected shape")
    return QuotaReservation(
        id=_text(row[0], "reservation id"),
        operation_id=_text(row[1], "operation id"),
        tenant_id=_text(row[2], "tenant id"),
        resource=_text(row[3], "resource"),
        amount=int(row[4]),
        state=ReservationState(_text(row[5], "reservation state")),
    )


def _quota_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{name} must be a non-empty string without surrounding whitespace")
    return value


def _quota_limit(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError("quota limit must be a non-negative integer")
    return value


def _quota_amount(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("quota amount must be a positive integer")
    return value
