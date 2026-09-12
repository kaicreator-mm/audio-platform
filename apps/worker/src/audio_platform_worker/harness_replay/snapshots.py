"""Read-only snapshot access for harness replay jobs.

Replay verifies pins against the durable Harness registry, so it must read
snapshots from the same PostgreSQL tables the ops API owns (Alembic migration
``0019_harness_registry``). This source maps ``harness_snapshots`` for SELECT
use only: it never creates the schema, never writes, and denies every
mutating unit-of-work member so a replay cannot mutate the registry even by
accident. Rows are bound back to frozen records with
``audio_harness.contracts.from_payload`` -- there is no second encoder and no
second hash; the store's stable ``snapshot_integrity`` alarm is translated
onto the ports' :class:`SnapshotIntegrityError`, and
``HarnessSnapshot.verify_integrity`` (called by ``verify_pinned_snapshot``)
remains the tamper check.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from audio_harness import contracts as hc
from audio_harness.persistence import (
    HarnessAliasRepository,
    HarnessPackageRepository,
    HarnessRegistryUnitOfWork,
    HarnessSnapshotRepository,
    HarnessVersionRepository,
    SnapshotIntegrityError,
)
from sqlalchemy import Column, MetaData, String, Table, Text, create_engine, select
from sqlalchemy.engine import Engine


class SnapshotStoreReadOnlyError(RuntimeError):
    """A mutating operation was attempted on the replay read-only source."""


class _ReadOnlySnapshotRepository:
    """The ``HarnessSnapshotRepository`` surface, reads only."""

    def __init__(self, source: ReplaySnapshotSource) -> None:
        self._source = source

    def get(self, snapshot_id: str) -> hc.HarnessSnapshot | None:
        return self._source.load_snapshot(snapshot_id)

    def get_for_version(self, version_id: str) -> hc.HarnessSnapshot | None:
        return self._source.load_latest_snapshot_for_version(version_id)

    def add(self, snapshot: hc.HarnessSnapshot) -> hc.HarnessSnapshot:
        raise SnapshotStoreReadOnlyError(
            "harness replay reads the registry; it never registers snapshots"
        )


class _ReadOnlyRegistryUnitOfWork:
    """Satisfies the UoW protocol surface while refusing every mutation."""

    def __init__(self, source: ReplaySnapshotSource) -> None:
        self._snapshots = _ReadOnlySnapshotRepository(source)

    @property
    def snapshots(self) -> HarnessSnapshotRepository:
        return self._snapshots

    @property
    def packages(self) -> HarnessPackageRepository:
        raise SnapshotStoreReadOnlyError("harness replay never reads or writes packages")

    @property
    def versions(self) -> HarnessVersionRepository:
        raise SnapshotStoreReadOnlyError("harness replay never reads or writes versions")

    @property
    def aliases(self) -> HarnessAliasRepository:
        raise SnapshotStoreReadOnlyError(
            "harness replay never consults aliases (pins are resolved values)"
        )

    def commit(self) -> None:
        raise SnapshotStoreReadOnlyError("harness replay is a dry run; nothing commits")

    def rollback(self) -> None:
        raise SnapshotStoreReadOnlyError("harness replay is a dry run; nothing rolls back")

    def __enter__(self) -> HarnessRegistryUnitOfWork:
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        return None


class ReplaySnapshotSource:
    """SELECT-only access to the durable ``harness_snapshots`` table."""

    def __init__(self, database_url: str, *, engine: Engine | None = None) -> None:
        self._engine = engine or create_engine(database_url, future=True, pool_pre_ping=True)
        self._table = Table(
            "harness_snapshots",
            MetaData(),
            Column("snapshot_id", String(200), primary_key=True),
            Column("package_id", String(200)),
            Column("version_id", String(300)),
            Column("compiler_version", String(100)),
            Column("compiled_at", String(40)),
            Column("content_hash", String(64)),
            Column("payload_json", Text),
        )

    @property
    def engine(self) -> Engine:
        return self._engine

    @contextmanager
    def unit_of_work(self) -> Iterator[HarnessRegistryUnitOfWork]:
        """Read-only transaction boundary for pin verification."""
        yield _ReadOnlyRegistryUnitOfWork(self)

    def _bind(self, row: Mapping[str, Any]) -> hc.HarnessSnapshot:
        payload = json.loads(row["payload_json"])
        if not isinstance(payload, dict):
            raise SnapshotIntegrityError("snapshot payload is not a JSON object")
        if payload.get("content_hash") != row["content_hash"]:
            # Stored column and stored payload disagree -> registry corruption
            # alarm (the ops store rejects such writes; this is tamper).
            raise SnapshotIntegrityError(
                f"snapshot {row['snapshot_id']}: payload hash does not match the stored column"
            )
        return hc.from_payload(hc.HarnessSnapshot, payload)

    def load_snapshot(self, snapshot_id: str) -> hc.HarnessSnapshot | None:
        with self._engine.connect() as conn:
            found = conn.execute(
                select(self._table).where(self._table.c.snapshot_id == snapshot_id)
            ).first()
        return self._bind(dict(found._mapping)) if found is not None else None

    def load_latest_snapshot_for_version(self, version_id: str) -> hc.HarnessSnapshot | None:
        statement = (
            select(self._table)
            .where(self._table.c.version_id == version_id)
            .order_by(self._table.c.compiled_at.desc(), self._table.c.snapshot_id.desc())
            .limit(1)
        )
        with self._engine.connect() as conn:
            found = conn.execute(statement).first()
        return self._bind(dict(found._mapping)) if found is not None else None


__all__ = ["ReplaySnapshotSource", "SnapshotStoreReadOnlyError"]
