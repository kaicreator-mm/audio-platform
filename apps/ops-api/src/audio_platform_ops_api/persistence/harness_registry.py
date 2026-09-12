"""SQLAlchemy store for the Harness registry (P0-03; alias audit P0-09).

Durable truth for packages, versions, aliases and compiled snapshots, plus the
append-only alias audit log. Schema is owned by Alembic
(``infra/postgres/alembic``, migrations ``0019_harness_registry`` and
``0020_harness_alias_audit``); ``create_schema`` exists only for the local
SQLite test profile, mirroring the compatibility repository's rule that an
API/worker process must never silently become a second schema owner.

Design rules this store deliberately keeps:

* It speaks canonical payload MAPPINGS and never imports
  ``audio_harness`` -- the ops-api dependency boundary (``test_boundary``)
  allows only ``adapters``/``burmese_music``. Anything that owns the
  contracts binds rows back to records with
  ``audio_harness.contracts.from_payload``.
* Rule conditions, primitive payloads and whole snapshots are stored as
  opaque immutable JSON values. The store never re-serializes them into
  columns and never recomputes content hashes (one canonical encoder lives
  in the harness contracts; a second encoder here would mean two hashes).
  Recomputation against the stored ``content_hash`` is therefore the
  consumer's/verifier's job (P0-05, tests).
* ``HarnessVersion`` identity is immutable: there is no update path except
  ``transition_version_status`` (CAS on ``expected_status`` along the frozen
  lifecycle edges), and the PostgreSQL migration adds a trigger that rejects
  identity-column updates at the database level (P0-05 Do/Don't).
* ``HarnessAlias`` moves are compare-and-set on a registry-side
  ``revision`` counter (0 = absent), mirroring the MLflow registry's
  alias table (PK (package, alias) pointing at a concrete version) but
  stricter: every move is conditioned on the reader's observed revision.
* Snapshots are write-once; the PostgreSQL migration blocks UPDATE on
  ``harness_snapshots`` with a trigger.
* Snapshots carry no authoring state: ``AUTHORING_ONLY_FIELDS`` do not exist
  on package/version/alias/snapshot records, so nothing authoring leaks into
  payloads or hashes (ADR-0033 authoring separation).

Error contract (translation layer for the harness ports lives in tests and
future application adapters): ``KeyError`` for unknown identity,
``ValueError`` for malformed input, ``RuntimeError`` with stable codes
``duplicate_record`` / ``alias_revision_conflict`` / ``version_status_conflict``
/ ``invalid_transition`` / ``snapshot_integrity``.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    and_,
    create_engine,
    event,
    insert,
    select,
    update,
)
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from .execution_context import bound_engine
from .harness_unit_of_work import HarnessRegistryUnitOfWork

#: Frozen lifecycle vocabulary + edges. Duplicated as literals because this
#: module cannot import ``audio_harness`` (see boundary rules above); the
#: frozen source of truth is ``audio_harness.contracts`` and the contract
#: tests pin both vocabularies against drift via the migration test.
_HARNESS_LIFECYCLE_TRANSITIONS: dict[str, frozenset[str]] = {
    "draft": frozenset({"proposed"}),
    "proposed": frozenset({"reviewed", "deprecated"}),
    "reviewed": frozenset({"validated", "deprecated"}),
    "validated": frozenset({"shadow", "deprecated"}),
    "shadow": frozenset({"active", "deprecated"}),
    "active": frozenset({"deprecated"}),
    "deprecated": frozenset(),
}
_HARNESS_STATUSES = frozenset(_HARNESS_LIFECYCLE_TRANSITIONS)
_HARNESS_EXECUTION_MODES = frozenset({"advisory", "assisted", "auto_with_gates", "rule_automated"})
_HARNESS_RISK_LEVELS = frozenset({"low", "medium", "high"})
_HARNESS_ALIAS_KINDS = frozenset({"active", "shadow", "candidate"})

#: The frozen snapshot payload identity (``audio_harness.contracts``
#: SCHEMA_SNAPSHOT). Stored as a literal for the same boundary reason.
_SNAPSHOT_SCHEMA_ID = "apx.harness.snapshot/v1"


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _loads(value: Any, default: Any = None) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


def _row(row: Any) -> dict[str, Any]:
    return dict(row._mapping)


def _check_vocab(value: str, allowed: frozenset[str], what: str) -> str:
    if value not in allowed:
        raise ValueError(f"{what} must be one of {sorted(allowed)}, got {value!r}")
    return value


def _decode_version(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    value["primitive_ids"] = _loads(value.pop("primitive_ids_json"), [])
    return value


def _decode_snapshot(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    payload = _loads(value.pop("payload_json"), None)
    if not isinstance(payload, Mapping):
        raise RuntimeError("snapshot_integrity")
    if payload.get("content_hash") != value["content_hash"]:
        raise RuntimeError("snapshot_integrity")
    value["payload"] = dict(payload)
    return value


def _enable_sqlite_fk(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


class HarnessRegistryStore:
    """Explicit Core store with a command-level transaction seam.

    Calls made outside a unit of work retain their short transaction
    behavior; calls made inside :class:`HarnessRegistryUnitOfWork` share its
    one connection.
    """

    def __init__(self, database_url: str, *, engine: Engine | None = None) -> None:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        engine_options: dict[str, Any] = {
            "future": True,
            "pool_pre_ping": True,
            "connect_args": connect_args,
        }
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            engine_options["poolclass"] = StaticPool
        self._engine = engine or create_engine(database_url, **engine_options)
        if self._engine.dialect.name == "sqlite":
            # Make the SQLite test profile enforce the same FK shapes the
            # PostgreSQL schema guarantees (SQLite defaults them to OFF).
            event.listens_for(self._engine, "connect")(_enable_sqlite_fk)
        self.lock = threading.RLock()
        self.metadata = MetaData()
        self._define_tables()

    @property
    def engine(self) -> Engine:
        """Resolve the engine this context executes against.

        Inside a :class:`HarnessRegistryUnitOfWork` the property returns that
        unit of work's bound connection facade; otherwise it returns the real
        engine.  The override is context-local.
        """

        bound = bound_engine()
        return bound if bound is not None else self._engine

    def unit_of_work(self) -> HarnessRegistryUnitOfWork:
        """Return the application transaction boundary for this store."""
        return HarnessRegistryUnitOfWork(self)

    # ---------------------------------------------------------------- tables

    def _define_tables(self) -> None:
        m = self.metadata
        self.harness_packages = Table(
            "harness_packages",
            m,
            Column("package_id", String(200), primary_key=True),
            Column("display_name", String(300), nullable=False),
            Column("description", Text, nullable=False),
            Column("depends_on_json", Text, nullable=False),
            Column("created_at", String(40), nullable=False),
            Column("updated_at", String(40), nullable=False),
        )
        self.harness_versions = Table(
            "harness_versions",
            m,
            # version_id is the derived "package_id@semver" identity.
            Column("version_id", String(300), primary_key=True),
            Column("package_id", String(200), nullable=False),
            Column("version", String(100), nullable=False),
            Column("status", String(40), nullable=False),
            Column("execution_mode", String(40), nullable=False),
            Column("risk_level", String(40), nullable=False),
            Column("primitive_ids_json", Text, nullable=False),
            Column("created_at", String(40), nullable=False),
            Column("created_by", String(200), nullable=False),
            Column("updated_at", String(40)),
            UniqueConstraint("package_id", "version", name="uq_harness_versions_package_version"),
            # FK target for the composite alias/snapshot foreign keys, which
            # is what makes cross-package aliases structurally impossible.
            UniqueConstraint(
                "package_id", "version_id", name="uq_harness_versions_package_version_id"
            ),
            CheckConstraint(
                "status IN "
                "('draft', 'proposed', 'reviewed', 'validated', 'shadow', 'active', "
                "'deprecated')",
                name="ck_harness_versions_status",
            ),
            CheckConstraint(
                "execution_mode IN ('advisory', 'assisted', 'auto_with_gates', 'rule_automated')",
                name="ck_harness_versions_execution_mode",
            ),
            CheckConstraint(
                "risk_level IN ('low', 'medium', 'high')",
                name="ck_harness_versions_risk_level",
            ),
            ForeignKeyConstraint(
                ["package_id"],
                ["harness_packages.package_id"],
                name="fk_harness_versions_package",
            ),
        )
        self.harness_aliases = Table(
            "harness_aliases",
            m,
            Column("package_id", String(200), primary_key=True),
            Column("alias", String(40), primary_key=True),
            Column("version_id", String(300), nullable=False),
            Column("revision", Integer, nullable=False),
            Column("updated_at", String(40), nullable=False),
            Column("updated_by", String(200), nullable=False),
            CheckConstraint(
                "alias IN ('active', 'shadow', 'candidate')",
                name="ck_harness_aliases_alias",
            ),
            CheckConstraint("revision >= 0", name="ck_harness_aliases_revision_nonneg"),
            ForeignKeyConstraint(
                ["package_id", "version_id"],
                ["harness_versions.package_id", "harness_versions.version_id"],
                name="fk_harness_aliases_version",
            ),
        )
        self.harness_snapshots = Table(
            "harness_snapshots",
            m,
            Column("snapshot_id", String(200), primary_key=True),
            Column("package_id", String(200), nullable=False),
            Column("version_id", String(300), nullable=False),
            Column("compiler_version", String(100), nullable=False),
            Column("compiled_at", String(40), nullable=False),
            Column("content_hash", String(64), nullable=False),
            Column("payload_json", Text, nullable=False),
            UniqueConstraint("content_hash", name="uq_harness_snapshots_content_hash"),
            CheckConstraint("length(content_hash) = 64", name="ck_harness_snapshots_hash_len"),
            ForeignKeyConstraint(
                ["package_id", "version_id"],
                ["harness_versions.package_id", "harness_versions.version_id"],
                name="fk_harness_snapshots_version",
            ),
        )
        # Append-only alias audit log (migration 0020). The registry stores
        # only the CURRENT alias pointer; the move history lives here and has
        # no update/delete path in the store (PostgreSQL additionally rejects
        # UPDATE/DELETE with a trigger).
        self.harness_alias_audit_log = Table(
            "harness_alias_audit_log",
            m,
            Column("id", Integer, primary_key=True, autoincrement=True),
            Column("package_id", String(200), nullable=False),
            Column("alias", String(40), nullable=False),
            Column("from_version_id", String(300)),
            Column("to_version_id", String(300), nullable=False),
            Column("revision", Integer, nullable=False),
            Column("updated_at", String(40), nullable=False),
            Column("updated_by", String(200), nullable=False),
            CheckConstraint(
                "alias IN ('active', 'shadow', 'candidate')",
                name="ck_harness_alias_audit_alias",
            ),
            CheckConstraint("revision >= 1", name="ck_harness_alias_audit_revision_pos"),
            ForeignKeyConstraint(
                ["package_id"],
                ["harness_packages.package_id"],
                name="fk_harness_alias_audit_package",
            ),
        )
        # Read-path indexes mirroring migration 0019/0020 so the local SQLite
        # profile exercises the same query shapes.
        Index(
            "ix_harness_versions_package",
            self.harness_versions.c.package_id,
            self.harness_versions.c.created_at,
        )
        Index(
            "ix_harness_snapshots_version",
            self.harness_snapshots.c.version_id,
            self.harness_snapshots.c.compiled_at,
        )
        Index("ix_harness_aliases_version", self.harness_aliases.c.version_id)
        Index(
            "ix_harness_alias_audit_alias",
            self.harness_alias_audit_log.c.package_id,
            self.harness_alias_audit_log.c.alias,
            self.harness_alias_audit_log.c.revision,
        )

    def create_schema(self) -> None:
        """Create tables only for the explicit SQLite test profile."""

        if self.engine.dialect.name != "sqlite":
            raise RuntimeError("production schema is owned by Alembic")
        self.metadata.create_all(self.engine)

    # -------------------------------------------------------------- packages

    def create_package(
        self,
        *,
        package_id: str,
        display_name: str,
        description: str,
        depends_on: Sequence[str],
        created_at: str,
        updated_at: str,
    ) -> dict[str, Any]:
        row = {
            "package_id": package_id,
            "display_name": display_name,
            "description": description,
            "depends_on": list(depends_on),
            "created_at": created_at,
            "updated_at": updated_at,
        }
        with self.engine.begin() as conn:
            existing = conn.execute(
                select(self.harness_packages).where(
                    self.harness_packages.c.package_id == package_id
                )
            ).first()
            if existing is not None:
                found = _decode_package(_row(existing))
                if found == row:
                    return found
                raise RuntimeError("duplicate_record")
            conn.execute(
                insert(self.harness_packages).values(
                    package_id=package_id,
                    display_name=display_name,
                    description=description,
                    depends_on_json=_json(list(depends_on)),
                    created_at=created_at,
                    updated_at=updated_at,
                )
            )
        return row

    def get_package(self, package_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.harness_packages).where(
                    self.harness_packages.c.package_id == package_id
                )
            ).first()
        return _decode_package(_row(found)) if found else None

    def list_packages(self) -> list[dict[str, Any]]:
        stmt = select(self.harness_packages).order_by(
            self.harness_packages.c.created_at, self.harness_packages.c.package_id
        )
        with self.engine.connect() as conn:
            return [_decode_package(_row(row)) for row in conn.execute(stmt)]

    # -------------------------------------------------------------- versions

    def create_version(
        self,
        *,
        package_id: str,
        version: str,
        status: str,
        execution_mode: str,
        risk_level: str,
        primitive_ids: Sequence[str],
        created_at: str,
        created_by: str,
        updated_at: str | None = None,
    ) -> dict[str, Any]:
        _check_vocab(status, _HARNESS_STATUSES, "status")
        _check_vocab(execution_mode, _HARNESS_EXECUTION_MODES, "execution_mode")
        _check_vocab(risk_level, _HARNESS_RISK_LEVELS, "risk_level")
        if not primitive_ids:
            raise ValueError("a version requires at least one primitive id")
        version_id = f"{package_id}@{version}"
        row = {
            "version_id": version_id,
            "package_id": package_id,
            "version": version,
            "status": status,
            "execution_mode": execution_mode,
            "risk_level": risk_level,
            "primitive_ids": list(primitive_ids),
            "created_at": created_at,
            "created_by": created_by,
            "updated_at": updated_at,
        }
        with self.engine.begin() as conn:
            existing = conn.execute(
                select(self.harness_versions).where(
                    self.harness_versions.c.version_id == version_id
                )
            ).first()
            if existing is not None:
                found = _decode_version(_row(existing))
                if found == row:
                    return found
                # HarnessVersion identity is immutable (A04): re-registering
                # the same identity with different content is a conflict.
                raise RuntimeError("duplicate_record")
            parent = conn.execute(
                select(self.harness_packages.c.package_id).where(
                    self.harness_packages.c.package_id == package_id
                )
            ).first()
            if parent is None:
                raise KeyError(package_id)
            conn.execute(
                insert(self.harness_versions).values(
                    version_id=version_id,
                    package_id=package_id,
                    version=version,
                    status=status,
                    execution_mode=execution_mode,
                    risk_level=risk_level,
                    primitive_ids_json=_json(list(primitive_ids)),
                    created_at=created_at,
                    created_by=created_by,
                    updated_at=updated_at,
                )
            )
        return row

    def get_version(self, version_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.harness_versions).where(
                    self.harness_versions.c.version_id == version_id
                )
            ).first()
        return _decode_version(_row(found)) if found else None

    def list_versions_for_package(self, package_id: str) -> list[dict[str, Any]]:
        stmt = (
            select(self.harness_versions)
            .where(self.harness_versions.c.package_id == package_id)
            .order_by(self.harness_versions.c.created_at, self.harness_versions.c.version_id)
        )
        with self.engine.connect() as conn:
            return [_decode_version(_row(row)) for row in conn.execute(stmt)]

    def transition_version_status(
        self, version_id: str, *, to_status: str, at: str, expected_status: str
    ) -> dict[str, Any]:
        _check_vocab(to_status, _HARNESS_STATUSES, "lifecycle status")
        _check_vocab(expected_status, _HARNESS_STATUSES, "lifecycle status")
        with self.engine.begin() as conn:
            found = conn.execute(
                select(self.harness_versions).where(
                    self.harness_versions.c.version_id == version_id
                )
            ).first()
            if found is None:
                raise KeyError(version_id)
            current = _decode_version(_row(found))
            if current["status"] != expected_status:
                raise RuntimeError("version_status_conflict")
            if (
                to_status != current["status"]
                and to_status not in _HARNESS_LIFECYCLE_TRANSITIONS[current["status"]]
            ):
                raise RuntimeError("invalid_transition")
            result = conn.execute(
                update(self.harness_versions)
                .where(
                    and_(
                        self.harness_versions.c.version_id == version_id,
                        self.harness_versions.c.status == expected_status,
                    )
                )
                .values(status=to_status, updated_at=at)
            )
            if result.rowcount != 1:
                raise RuntimeError("version_status_conflict")
            current["status"] = to_status
            current["updated_at"] = at
            return current

    # --------------------------------------------------------------- aliases

    def set_alias(
        self,
        *,
        package_id: str,
        alias: str,
        version_id: str,
        updated_at: str,
        updated_by: str,
        expected_revision: int,
    ) -> dict[str, Any]:
        _check_vocab(alias, _HARNESS_ALIAS_KINDS, "alias kind")
        if expected_revision < 0:
            raise ValueError("expected_revision must be >= 0")
        with self.engine.begin() as conn:
            target = conn.execute(
                select(self.harness_versions.c.version_id).where(
                    and_(
                        self.harness_versions.c.version_id == version_id,
                        self.harness_versions.c.package_id == package_id,
                    )
                )
            ).first()
            if target is None:
                raise KeyError(version_id)
            current = conn.execute(
                select(self.harness_aliases).where(
                    and_(
                        self.harness_aliases.c.package_id == package_id,
                        self.harness_aliases.c.alias == alias,
                    )
                )
            ).first()
            current_revision = int(_row(current)["revision"]) if current is not None else 0
            if current_revision != expected_revision:
                raise RuntimeError("alias_revision_conflict")
            next_revision = expected_revision + 1
            if current is None:
                try:
                    conn.execute(
                        insert(self.harness_aliases).values(
                            package_id=package_id,
                            alias=alias,
                            version_id=version_id,
                            revision=next_revision,
                            updated_at=updated_at,
                            updated_by=updated_by,
                        )
                    )
                except IntegrityError:
                    # A concurrent writer created the alias first: the CAS lost.
                    raise RuntimeError("alias_revision_conflict") from None
            else:
                result = conn.execute(
                    update(self.harness_aliases)
                    .where(
                        and_(
                            self.harness_aliases.c.package_id == package_id,
                            self.harness_aliases.c.alias == alias,
                            self.harness_aliases.c.revision == expected_revision,
                        )
                    )
                    .values(
                        version_id=version_id,
                        revision=next_revision,
                        updated_at=updated_at,
                        updated_by=updated_by,
                    )
                )
                if result.rowcount != 1:
                    raise RuntimeError("alias_revision_conflict")
        return {
            "package_id": package_id,
            "alias": alias,
            "version_id": version_id,
            "revision": next_revision,
            "updated_at": updated_at,
            "updated_by": updated_by,
        }

    def get_alias(self, package_id: str, alias: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.harness_aliases).where(
                    and_(
                        self.harness_aliases.c.package_id == package_id,
                        self.harness_aliases.c.alias == alias,
                    )
                )
            ).first()
        return _row(found) if found else None

    def list_aliases_for_package(self, package_id: str) -> list[dict[str, Any]]:
        stmt = (
            select(self.harness_aliases)
            .where(self.harness_aliases.c.package_id == package_id)
            .order_by(self.harness_aliases.c.alias)
        )
        with self.engine.connect() as conn:
            return [_row(row) for row in conn.execute(stmt)]

    # ------------------------------------------------------------- snapshots

    def create_snapshot(
        self,
        payload: Mapping[str, Any],
        *,
        snapshot_id: str,
        package_id: str,
        version_id: str,
        compiler_version: str,
        compiled_at: str,
        content_hash: str,
    ) -> dict[str, Any]:
        if payload.get("schema") != _SNAPSHOT_SCHEMA_ID:
            raise ValueError(
                f"payload schema identity must be {_SNAPSHOT_SCHEMA_ID!r}, "
                f"got {payload.get('schema')!r}"
            )
        for field, value in (
            ("snapshot_id", snapshot_id),
            ("package_id", package_id),
            ("version_id", version_id),
            ("compiler_version", compiler_version),
            ("compiled_at", compiled_at),
            ("content_hash", content_hash),
        ):
            if payload.get(field) != value:
                raise ValueError(f"payload/column mismatch on {field}")
        if not isinstance(content_hash, str) or len(content_hash) != 64:
            raise ValueError("content_hash must be a 64 character sha256 hex digest")
        payload_json = _json(dict(payload))
        with self.engine.begin() as conn:
            existing = conn.execute(
                select(self.harness_snapshots).where(
                    self.harness_snapshots.c.snapshot_id == snapshot_id
                )
            ).first()
            if existing is not None:
                found = _decode_snapshot(_row(existing))
                if found["payload"] == dict(payload):
                    return found
                # Snapshots are write-once: same id with different content
                # (or a different hash) is a conflict, never an overwrite.
                raise RuntimeError("duplicate_record")
            hash_owner = conn.execute(
                select(self.harness_snapshots.c.snapshot_id).where(
                    self.harness_snapshots.c.content_hash == content_hash
                )
            ).first()
            if hash_owner is not None:
                raise RuntimeError("duplicate_record")
            parent = conn.execute(
                select(self.harness_versions.c.version_id).where(
                    and_(
                        self.harness_versions.c.version_id == version_id,
                        self.harness_versions.c.package_id == package_id,
                    )
                )
            ).first()
            if parent is None:
                raise KeyError(version_id)
            conn.execute(
                insert(self.harness_snapshots).values(
                    snapshot_id=snapshot_id,
                    package_id=package_id,
                    version_id=version_id,
                    compiler_version=compiler_version,
                    compiled_at=compiled_at,
                    content_hash=content_hash,
                    payload_json=payload_json,
                )
            )
        return {
            "snapshot_id": snapshot_id,
            "package_id": package_id,
            "version_id": version_id,
            "compiler_version": compiler_version,
            "compiled_at": compiled_at,
            "content_hash": content_hash,
            "payload": dict(payload),
        }

    def get_snapshot(self, snapshot_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.harness_snapshots).where(
                    self.harness_snapshots.c.snapshot_id == snapshot_id
                )
            ).first()
        return _decode_snapshot(_row(found)) if found else None

    def get_latest_snapshot_for_version(self, version_id: str) -> dict[str, Any] | None:
        stmt = (
            select(self.harness_snapshots)
            .where(self.harness_snapshots.c.version_id == version_id)
            .order_by(
                self.harness_snapshots.c.compiled_at.desc(),
                self.harness_snapshots.c.snapshot_id.desc(),
            )
            .limit(1)
        )
        with self.engine.connect() as conn:
            found = conn.execute(stmt).first()
        return _decode_snapshot(_row(found)) if found else None

    def list_snapshots_for_package(self, package_id: str) -> list[dict[str, Any]]:
        """Snapshot identity per row (no payload bodies) for one package."""

        stmt = (
            select(
                self.harness_snapshots.c.snapshot_id,
                self.harness_snapshots.c.package_id,
                self.harness_snapshots.c.version_id,
                self.harness_snapshots.c.compiler_version,
                self.harness_snapshots.c.compiled_at,
                self.harness_snapshots.c.content_hash,
            )
            .where(self.harness_snapshots.c.package_id == package_id)
            .order_by(self.harness_snapshots.c.compiled_at, self.harness_snapshots.c.snapshot_id)
        )
        with self.engine.connect() as conn:
            return [dict(row._mapping) for row in conn.execute(stmt)]

    # ------------------------------------------------------------------ audit

    def append_alias_audit_entry(
        self,
        *,
        package_id: str,
        alias: str,
        from_version_id: str | None,
        to_version_id: str,
        revision: int,
        updated_at: str,
        updated_by: str,
    ) -> dict[str, Any]:
        """Append one committed alias move (creation moves from ``None``).

        Called inside a unit of work the entry joins the caller's transaction,
        so the move and its audit row commit or roll back together.
        """

        _check_vocab(alias, _HARNESS_ALIAS_KINDS, "alias kind")
        if revision < 1:
            raise ValueError("audit revision must be a positive integer")
        row = {
            "package_id": package_id,
            "alias": alias,
            "from_version_id": from_version_id,
            "to_version_id": to_version_id,
            "revision": revision,
            "updated_at": updated_at,
            "updated_by": updated_by,
        }
        with self.engine.begin() as conn:
            parent = conn.execute(
                select(self.harness_packages.c.package_id).where(
                    self.harness_packages.c.package_id == package_id
                )
            ).first()
            if parent is None:
                raise KeyError(package_id)
            conn.execute(insert(self.harness_alias_audit_log).values(**row))
        return row

    def list_alias_audit_entries(self, package_id: str, alias: str) -> list[dict[str, Any]]:
        _check_vocab(alias, _HARNESS_ALIAS_KINDS, "alias kind")
        stmt = (
            select(self.harness_alias_audit_log)
            .where(
                and_(
                    self.harness_alias_audit_log.c.package_id == package_id,
                    self.harness_alias_audit_log.c.alias == alias,
                )
            )
            .order_by(
                self.harness_alias_audit_log.c.revision,
                self.harness_alias_audit_log.c.id,
            )
        )
        with self.engine.connect() as conn:
            return [_row(row) for row in conn.execute(stmt)]


def _decode_package(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    value["depends_on"] = _loads(value.pop("depends_on_json"), [])
    return value


__all__ = ["HarnessRegistryStore"]
