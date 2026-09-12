"""SQLAlchemy and in-memory repositories for the internal app.

The SQLAlchemy repository uses plain Core tables so the transaction boundary is
visible in one place and the service remains independent of ORM model classes.
SQLite is the supported standalone default; PostgreSQL is an optional backend
for deployments that need stronger multi-process concurrency or remote storage.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import threading
import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    and_,
    create_engine,
    event,
    func,
    insert,
    or_,
    select,
    update,
)
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

_JOB_TRANSITIONS: dict[str, frozenset[str]] = {
    "created": frozenset({"queued"}),
    "queued": frozenset({"running", "cancelled"}),
    "running": frozenset({"queued", "succeeded", "failed", "cancelled"}),
    "failed": frozenset({"queued"}),
    "succeeded": frozenset(),
    "cancelled": frozenset(),
}
_PERFORMER_TASK_STATES = frozenset({"authorized", "in_progress", "completed", "cancelled"})
_PERFORMANCE_ORDER_STATES = frozenset(
    {"not_requested", "preparing", "queued", "recorded", "accepted", "rejected"}
)
_PERFORMANCE_ORDER_TRANSITIONS: dict[str, frozenset[str]] = {
    "not_requested": frozenset({"preparing"}),
    "preparing": frozenset({"queued", "rejected"}),
    "queued": frozenset({"recorded", "rejected"}),
    "recorded": frozenset({"accepted", "rejected"}),
    "accepted": frozenset(),
    "rejected": frozenset({"preparing"}),
}


def _validate_job_transition(current: str, next_state: str) -> None:
    if current == next_state:
        return
    if current not in _JOB_TRANSITIONS or next_state not in _JOB_TRANSITIONS[current]:
        raise RuntimeError("invalid_transition")


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime | None = None) -> str:
    return (value or _now()).isoformat()


def _encode_cursor(created_at: object, row_id: object) -> str:
    """Encode the complete stable sort tuple as an opaque base64url token."""

    payload = f"{created_at}\x00{row_id}".encode()
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _decode_cursor(value: str) -> tuple[str, str]:
    if not isinstance(value, str) or not value or len(value) > 300:
        raise ValueError("cursor is invalid")
    try:
        padding = "=" * (-len(value) % 4)
        decoded = base64.urlsafe_b64decode((value + padding).encode("ascii")).decode("utf-8")
    except (UnicodeDecodeError, ValueError, binascii.Error) as exc:
        raise ValueError("cursor is invalid") from exc
    parts = decoded.split("\x00")
    if len(parts) != 2 or not all(parts):
        raise ValueError("cursor is invalid")
    return parts[0], parts[1]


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


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _row(row: Any) -> dict[str, Any]:
    return dict(row._mapping)


def _decode_song(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    value["media_metadata"] = _loads(value.pop("media_metadata_json", None), {})
    return value


def _decode_asset(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    value["metadata"] = _loads(value.pop("metadata_json", None), {})
    return value


def _decode_version(row: Mapping[str, Any], assets: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    value = dict(row)
    # The SQL table calls this column ``work_id`` for compatibility with the
    # existing foundation schema, while the application/API contract calls it
    # ``song_id``. Expose the contract name from both repository adapters.
    value.setdefault("song_id", value.get("work_id"))
    value["asset_links"] = [
        {"role": asset["role"], "asset": dict(asset["asset"])} for asset in assets
    ]
    return value


def _decode_activity(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    value["details"] = _loads(value.pop("details_json", None), {})
    return value


def _decode_eval_run(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    value["result"] = _loads(value.pop("result_json", None), None)
    return value


def _decode_evidence(row: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(row)
    value["evidence"] = _loads(value.pop("evidence_json", None), {})
    return value


class SqlAlchemyLibraryRepository:
    """Explicit Core repository with a command-level transaction seam.

    Calls made outside a unit of work retain their short transaction behavior;
    calls made inside :class:`RepositoryUnitOfWork` share its connection.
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
            is_memory = database_url in {"sqlite://", "sqlite:///:memory:"}

            @event.listens_for(self._engine, "connect")
            def _configure_sqlite(dbapi_connection: Any, _connection_record: Any) -> None:
                cursor = dbapi_connection.cursor()
                try:
                    cursor.execute("PRAGMA foreign_keys=ON")
                    cursor.execute("PRAGMA busy_timeout=5000")
                    if not is_memory:
                        cursor.execute("PRAGMA journal_mode=WAL")
                        cursor.execute("PRAGMA synchronous=NORMAL")
                finally:
                    cursor.close()

        self.metadata = MetaData()
        self._define_tables()

    @property
    def engine(self) -> Engine:
        """Resolve the engine this context executes against.

        Inside a :class:`RepositoryUnitOfWork` the property returns that unit
        of work's bound connection facade; otherwise it returns the real
        engine.  The override is context-local, so concurrent requests never
        observe another request's transaction.
        """

        from .execution_context import bound_engine

        bound = bound_engine()
        return bound if bound is not None else self._engine

    def unit_of_work(self) -> Any:
        """Return the application transaction boundary for this repository."""

        from .unit_of_work import RepositoryUnitOfWork

        return RepositoryUnitOfWork(self)

    def _define_tables(self) -> None:
        m = self.metadata
        self.operators = Table(
            "operators",
            m,
            Column("id", String(200), primary_key=True),
            Column("handle", String(200), unique=True, nullable=False),
            Column("display_name", String(300), nullable=False),
            Column("role", String(40), nullable=False),
            Column("disabled", Boolean, nullable=False, default=False),
            Column("revision", Integer, nullable=False, default=0),
            Column("created_at", String(40), nullable=False),
            Column("updated_at", String(40), nullable=False),
        )
        self.songs = Table(
            "songs",
            m,
            Column("id", String(200), primary_key=True),
            Column("title", String(300), nullable=False),
            Column("status", String(40), nullable=False),
            Column("revision", Integer, nullable=False),
            Column("active_version_id", String(200)),
            Column("created_by", String(200), nullable=False),
            Column("source_root", Text),
            Column("relative_path", Text),
            Column("size_bytes", Integer),
            Column("content_hash", String(64)),
            Column("media_type", String(120)),
            Column("media_metadata_json", Text),
            Column("created_at", String(40), nullable=False),
            Column("updated_at", String(40), nullable=False),
            CheckConstraint("status IN ('draft', 'active')", name="ck_songs_status"),
            CheckConstraint("revision >= 0", name="ck_songs_revision_nonneg"),
            CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="ck_songs_size_nonneg"),
        )
        self.assets = Table(
            "assets",
            m,
            Column("id", String(200), primary_key=True),
            Column("kind", String(80), nullable=False),
            Column("object_uri", Text, unique=True, nullable=False),
            Column("content_hash", String(64), nullable=False),
            Column("size_bytes", Integer, nullable=False),
            Column("media_type", String(120), nullable=False),
            Column("sample_rate_hz", Integer),
            Column("frame_count", Integer),
            Column("source_path", Text),
            Column("metadata_json", Text),
            Column("created_by", String(200), nullable=False),
            Column("created_at", String(40), nullable=False),
            CheckConstraint("size_bytes >= 0", name="ck_assets_size_nonneg"),
            CheckConstraint(
                "sample_rate_hz IS NULL OR sample_rate_hz >= 0",
                name="ck_assets_sample_rate_nonneg",
            ),
            CheckConstraint(
                "frame_count IS NULL OR frame_count >= 0", name="ck_assets_frame_count_nonneg"
            ),
        )
        self.versions = Table(
            "track_versions",
            m,
            # Mirror the accepted PostgreSQL foundation schema (text ids).
            Column("id", Text, primary_key=True),
            Column("work_id", Text, nullable=False),
            Column("assets_json", JSON, nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False),
        )
        self.version_lifecycle = Table(
            "version_lifecycle",
            m,
            Column("version_id", Text, primary_key=True),
            Column("state", Text, nullable=False),
            Column("updated_at", DateTime(timezone=True), nullable=False),
        )
        self.version_assets = Table(
            "version_assets",
            m,
            Column("version_id", String(200), primary_key=True),
            Column("role", String(120), primary_key=True),
            Column("asset_id", String(200), nullable=False),
            Column("created_at", String(40), nullable=False),
        )
        self.jobs = Table(
            "jobs",
            m,
            Column("id", String(200), primary_key=True),
            Column("kind", String(80), nullable=False),
            Column("queue", String(80), nullable=False),
            Column("state", String(40), nullable=False),
            Column("idempotency_key", String(300), unique=True, nullable=False),
            Column("operation_id", String(200)),
            Column("payload_hash", String(64), nullable=False),
            Column("payload_json", Text, nullable=False),
            Column("result_json", Text),
            Column("error_code", String(80)),
            Column("error_message", Text),
            Column("attempt_count", Integer, nullable=False),
            Column("max_attempts", Integer, nullable=False),
            Column("correlation_id", String(128), nullable=False),
            Column("requested_by", String(200), nullable=False),
            Column("cancel_requested", Boolean, nullable=False),
            Column("progress", Integer, nullable=False, default=0),
            Column("queued_at", String(40)),
            Column("started_at", String(40)),
            Column("finished_at", String(40)),
            Column("heartbeat_at", String(40)),
            Column("created_at", String(40), nullable=False),
            Column("updated_at", String(40), nullable=False),
            CheckConstraint(
                "state IN ('created', 'queued', 'running', 'succeeded', 'failed', 'cancelled')",
                name="ck_jobs_state",
            ),
            CheckConstraint("attempt_count >= 0", name="ck_jobs_attempts_nonneg"),
            CheckConstraint("max_attempts >= 1", name="ck_jobs_max_attempts_positive"),
            CheckConstraint("progress >= 0 AND progress <= 100", name="ck_jobs_progress_range"),
        )
        self.operations = Table(
            "transform_operations",
            m,
            Column("id", Text, primary_key=True),
            Column("type", Text, nullable=False),
            Column("output_version_id", Text, nullable=False),
            Column("execution_record_id", Text),
            Column("parameters_json", JSON, nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False),
        )
        self.operation_inputs = Table(
            "operation_inputs",
            m,
            Column("operation_id", Text, primary_key=True),
            Column("role", Text, primary_key=True),
            Column("version_id", Text, nullable=False),
        )
        self.activities = Table(
            "activities",
            m,
            Column("id", String(200), primary_key=True),
            Column("song_id", String(200), nullable=False),
            Column("operation_id", String(200)),
            Column("kind", String(120), nullable=False),
            Column("actor_id", String(200)),
            Column("details_json", Text, nullable=False),
            Column("occurred_at", String(40), nullable=False),
        )
        self.uploads = Table(
            "upload_sessions",
            m,
            Column("id", String(200), primary_key=True),
            Column("operator_id", String(200), nullable=False),
            Column("song_id", String(200), nullable=False),
            Column("filename", String(300), nullable=False),
            Column("media_type", String(120), nullable=False),
            Column("size_bytes", Integer, nullable=False),
            Column("content_hash", String(64), nullable=False),
            Column("multipart", Boolean, nullable=False),
            Column("bucket", String(200), nullable=False, default="reference-ingestion"),
            Column("object_key", Text, nullable=False, default=""),
            Column("object_uri", Text),
            Column("multipart_upload_id", String(300)),
            Column("completed_parts_json", Text, nullable=False, default="[]"),
            Column("path", Text, nullable=False),
            Column("token_hash", String(64), nullable=False),
            Column("state", String(40), nullable=False),
            Column("asset_id", String(200)),
            Column("expires_at", String(40), nullable=False),
            Column("revision", Integer, nullable=False, default=0),
            Column("created_at", String(40), nullable=False),
            Column("updated_at", String(40), nullable=False),
            CheckConstraint(
                "state IN ('created', 'uploading', 'completed', 'imported', 'expired', 'complete')",
                name="ck_uploads_state",
            ),
            CheckConstraint("revision >= 0", name="ck_uploads_revision_nonneg"),
            CheckConstraint("size_bytes >= 0", name="ck_uploads_size_nonneg"),
        )
        # Analysis artifacts map to the immutable foundation table rather than
        # creating a vertical shadow table. ``version_artifacts`` is the
        # canonical link and its type must match the artifact row on Postgres.
        self.artifacts = Table(
            "artifact_blobs",
            m,
            # Mirror the accepted PostgreSQL foundation schema: text columns
            # for identifiers, char(64) hashes, jsonb payloads.
            Column("id", Text, primary_key=True),
            Column("cache_key", String(64), unique=True, nullable=False),
            Column("type", Text, nullable=False),
            Column("producer", Text, nullable=False),
            Column("model_checkpoint", Text, nullable=False),
            Column("preprocessing_version", Text, nullable=False),
            Column("input_audio_hash", String(64), nullable=False),
            Column("schema_version", Text, nullable=False),
            Column("payload_uri", Text, nullable=False),
            Column("payload_hash", String(64), nullable=False),
            Column("parameters_json", JSON, nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False),
        )
        self.version_artifacts = Table(
            "version_artifacts",
            m,
            # The accepted PostgreSQL foundation schema stores these as text;
            # the compatibility metadata mirrors that reality exactly.
            Column("version_id", Text, primary_key=True),
            Column("artifact_id", Text, primary_key=True),
            Column("type", Text, nullable=False),
            Column("linked_at", DateTime(timezone=True), nullable=False),
        )
        self.eval_runs = Table(
            "eval_runs",
            m,
            Column("id", String(200), primary_key=True),
            Column("spec_id", String(200), nullable=False),
            Column("spec_hash", String(64), nullable=False),
            Column("candidate", String(300), nullable=False),
            Column("dataset_hash", String(64), nullable=False),
            Column("state", String(40), nullable=False),
            Column("result_json", Text),
            Column("passed", Boolean),
            Column("created_by", String(200), nullable=False),
            Column("created_at", String(40), nullable=False),
            Column("closed_at", String(40)),
        )
        self.ratings = Table(
            "eval_ratings",
            m,
            Column("id", String(200), primary_key=True),
            Column("run_id", String(200), nullable=False),
            Column("item_id", String(200), nullable=False),
            Column("metric_id", String(200), nullable=False),
            Column("rater_id", String(200), nullable=False),
            Column("value_json", Text, nullable=False),
            Column("created_at", String(40), nullable=False),
        )
        self.audit = Table(
            "audit_events",
            m,
            Column("id", String(200), primary_key=True),
            Column("operator_id", String(200)),
            Column("action", String(120), nullable=False),
            Column("resource_type", String(120), nullable=False),
            Column("resource_id", String(200), nullable=False),
            Column("correlation_id", String(128)),
            Column("details_json", Text, nullable=False),
            Column("occurred_at", String(40), nullable=False),
        )
        self.eval_objectives = Table(
            "eval_objectives",
            m,
            Column("run_id", String(200), primary_key=True),
            Column("metric_id", String(200), primary_key=True),
            Column("required_coverage", Integer, nullable=False),
            Column("required_raters", Integer, nullable=False),
            Column("threshold_json", JSON, nullable=False),
        )
        self.eval_evidence_bindings = Table(
            "eval_evidence_bindings",
            m,
            Column("run_id", String(200), primary_key=True),
            Column("spec_id", String(200), primary_key=True),
            Column("spec_hash", String(64), primary_key=True),
            Column("candidate", String(300), primary_key=True),
            Column("evidence_run_id", String(200), primary_key=True),
        )
        # The phase-2 foundation owns this immutable table.  Keeping a Core
        # mapping here lets the internal app query retained evidence without
        # creating a vertical shadow table; PostgreSQL deployments already
        # receive it from 001_phase2_foundation.sql.
        self.eval_evidence = Table(
            "eval_evidence",
            m,
            Column("spec_id", String(200), primary_key=True),
            Column("spec_hash", String(64), primary_key=True),
            Column("candidate", String(300), primary_key=True),
            Column("run_id", String(200), primary_key=True),
            Column("dataset_hash", String(64), nullable=False),
            Column("result_hash", String(64), nullable=False),
            Column("run_ref", Text, nullable=False),
            Column("passed", Boolean, nullable=False),
            Column("evidence_json", JSON, nullable=False),
            Column("created_at", String(40), nullable=False),
        )
        self.qc_results = Table(
            "qc_results",
            m,
            Column("id", String(200), primary_key=True),
            Column("version_id", String(200), nullable=False),
            Column("checks_json", JSON, nullable=False),
            Column("submitted_by", String(200), nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False),
        )
        self.performer_tasks = Table(
            "performer_tasks",
            m,
            Column("id", String(200), primary_key=True),
            Column("song_id", String(200), nullable=False),
            Column("performer_ref", String(300), nullable=False),
            Column("rights_evidence_ref", Text, nullable=False),
            Column("state", String(40), nullable=False),
            Column("due_at", DateTime(timezone=True)),
            Column("revision", Integer, nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False),
            Column("updated_at", DateTime(timezone=True), nullable=False),
        )
        self.performance_orders = Table(
            "performance_orders",
            m,
            Column("id", String(200), primary_key=True),
            Column("version_id", String(200), nullable=False),
            Column("performer_task_id", String(200)),
            Column("state", String(40), nullable=False),
            Column("assignments_json", JSON, nullable=False),
            Column("clone_licence_id", String(300)),
            Column("revision", Integer, nullable=False),
            Column("created_by", String(200), nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False),
            Column("updated_at", DateTime(timezone=True), nullable=False),
        )
        # Read-path indexes mirroring the PostgreSQL migration 0018 so the
        # local SQLite profile exercises the same query shapes.
        Index(
            "ix_jobs_dispatchable",
            self.jobs.c.created_at,
            self.jobs.c.id,
            sqlite_where=self.jobs.c.state.in_(["created", "queued"]),
            postgresql_where=self.jobs.c.state.in_(["created", "queued"]),
        )
        Index(
            "ix_jobs_stale_running",
            self.jobs.c.heartbeat_at,
            self.jobs.c.created_at,
            self.jobs.c.id,
            sqlite_where=and_(
                self.jobs.c.state == "running", self.jobs.c.heartbeat_at.is_not(None)
            ),
            postgresql_where=and_(
                self.jobs.c.state == "running", self.jobs.c.heartbeat_at.is_not(None)
            ),
        )
        Index("ix_jobs_created", self.jobs.c.created_at)
        Index(
            "ix_versions_work",
            self.versions.c.work_id,
            self.versions.c.created_at,
            self.versions.c.id,
        )
        Index("ix_version_assets_asset", self.version_assets.c.asset_id)
        Index("ix_activities_song", self.activities.c.song_id, self.activities.c.occurred_at)
        Index("ix_eval_ratings_run", self.ratings.c.run_id)
        Index("ix_eval_runs_state", self.eval_runs.c.state)
        Index("ix_performer_tasks_song", self.performer_tasks.c.song_id)
        Index("ix_performance_orders_version", self.performance_orders.c.version_id)

    def create_schema(self) -> None:
        """Create tables only for the explicit SQLite test profile.

        Durable deployments must run Alembic.  Keeping this compatibility
        helper bounded to SQLite prevents an API/worker process from silently
        becoming a second production schema owner.
        """

        if self.engine.dialect.name != "sqlite":
            raise RuntimeError("production schema is owned by Alembic")
        self.metadata.create_all(self.engine)

    def seed_operator(
        self, *, operator_id: str = "operator_local", handle: str = "local", role: str = "admin"
    ) -> Mapping[str, Any]:
        existing = self.get_operator(operator_id)
        if existing:
            return existing
        now = _iso()
        values = {
            "id": operator_id,
            "handle": handle,
            "display_name": "Local operator",
            "role": role,
            "disabled": False,
            "revision": 0,
            "created_at": now,
            "updated_at": now,
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.operators).values(**values))
        return values

    def create_song(self, title: str, operator_id: str, **values: Any) -> Mapping[str, Any]:
        song_id = values.pop("song_id", _id("song"))
        now = _iso()
        row = {
            "id": song_id,
            "title": title,
            "status": values.pop("status", "draft"),
            "revision": 0,
            "active_version_id": None,
            "created_by": operator_id,
            "source_root": values.pop("source_root", None),
            "relative_path": values.pop("relative_path", None),
            "size_bytes": values.pop("size_bytes", None),
            "content_hash": values.pop("content_hash", None),
            "media_type": values.pop("media_type", None),
            "media_metadata_json": _json(values.pop("media_metadata", {})),
            "created_at": now,
            "updated_at": now,
        }
        with self.engine.begin() as conn:
            try:
                conn.execute(insert(self.songs).values(**row))
            except Exception:
                found = self.get_song(song_id)
                if found is not None:
                    if found.get("title") != title or found.get("created_by") != operator_id:
                        raise RuntimeError("content_conflict") from None
                    return found
                raise
        return _decode_song(row)

    def get_song(self, song_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(select(self.songs).where(self.songs.c.id == song_id)).first()
        return _decode_song(_row(found)) if found else None

    def list_songs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        query: str | None = None,
        status: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = (
            select(self.songs).order_by(self.songs.c.created_at, self.songs.c.id).limit(limit + 1)
        )
        if query:
            stmt = stmt.where(self.songs.c.title.ilike(f"%{query}%"))
        if status:
            stmt = stmt.where(self.songs.c.status == status)
        if cursor:
            cursor_created_at, cursor_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    self.songs.c.created_at > cursor_created_at,
                    and_(
                        self.songs.c.created_at == cursor_created_at,
                        self.songs.c.id > cursor_id,
                    ),
                )
            )
        with self.engine.connect() as conn:
            rows = [_decode_song(_row(row)) for row in conn.execute(stmt)]
        page = rows[:limit]
        next_cursor = (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )
        return page, next_cursor

    def create_asset(self, **values: Any) -> Mapping[str, Any]:
        asset_id = str(values["asset_id"])
        existing = self.get_asset(asset_id)
        if existing is not None:
            comparable = {
                key: existing.get(key)
                for key in ("kind", "object_uri", "content_hash", "size_bytes", "media_type")
            }
            requested = {
                "kind": values["kind"],
                "object_uri": values["object_uri"],
                "content_hash": values["content_hash"],
                "size_bytes": values["size_bytes"],
                "media_type": values["media_type"],
            }
            if comparable != requested:
                raise RuntimeError("content_conflict")
            return existing
        now = _iso()
        row = {
            "id": asset_id,
            "kind": values["kind"],
            "object_uri": values["object_uri"],
            "content_hash": values["content_hash"],
            "size_bytes": values["size_bytes"],
            "media_type": values["media_type"],
            "sample_rate_hz": values.get("sample_rate_hz"),
            "frame_count": values.get("frame_count"),
            "source_path": values.get("source_path"),
            "metadata_json": _json(values.get("metadata", {})),
            "created_by": values.get("operator_id", "operator_local"),
            "created_at": now,
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.assets).values(**row))
        return _decode_asset(row)

    def get_asset(self, asset_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(select(self.assets).where(self.assets.c.id == asset_id)).first()
        return _decode_asset(_row(found)) if found else None

    def create_version(
        self,
        *,
        song_id: str,
        asset_id: str,
        role: str,
        operator_id: str,
        version_id: str | None = None,
    ) -> Mapping[str, Any]:
        if self.get_song(song_id) is None:
            raise KeyError(song_id)
        if self.get_asset(asset_id) is None:
            raise KeyError(asset_id)
        version_id = version_id or _id("version")
        existing = self.get_version(version_id)
        if existing is not None:
            links = existing.get("asset_links", [])
            if existing.get("song_id") != song_id or not any(
                link.get("role") == role and link.get("asset", {}).get("id") == asset_id
                for link in links
                if isinstance(link, Mapping)
            ):
                raise RuntimeError("content_conflict")
            return existing
        now = _iso()
        now_dt = _now()
        row = {
            "id": version_id,
            "work_id": song_id,
            "assets_json": {role: asset_id},
            "created_at": now_dt,
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.versions).values(**row))
            conn.execute(
                insert(self.version_lifecycle).values(
                    version_id=version_id, state="draft", updated_at=func.now()
                )
            )
            conn.execute(
                insert(self.version_assets).values(
                    version_id=version_id, role=role, asset_id=asset_id, created_at=now
                )
            )
            conn.execute(
                insert(self.activities).values(
                    id=_id("activity"),
                    song_id=song_id,
                    operation_id=None,
                    kind="version.created",
                    actor_id=operator_id,
                    details_json=_json({"version_id": version_id}),
                    occurred_at=now,
                )
            )
        return self.get_version(version_id) or {}

    def create_operation(
        self,
        *,
        operation_type: str,
        output_version_id: str,
        input_version_ids_by_role: Mapping[str, str],
        parameters: Mapping[str, Any] | None = None,
        execution_record_id: str | None = None,
        operation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Persist one transform operation and its labelled input edges.

        The local metadata analyzer deliberately does not call this method:
        metadata is an artifact attached to an existing version, not a new
        audio transform. Gated transforms can use the same canonical store.
        """

        selected_id = operation_id or _id("operation")
        existing = self.get_operation(selected_id)
        normalized_inputs = dict(sorted(input_version_ids_by_role.items()))
        if existing is not None:
            if (
                existing.get("type") != operation_type
                or existing.get("output_version_id") != output_version_id
                or dict(existing.get("input_version_ids_by_role", {})) != normalized_inputs
            ):
                raise RuntimeError("content_conflict")
            return existing
        with self.engine.connect() as conn:
            producer = conn.execute(
                select(self.operations.c.id).where(
                    self.operations.c.output_version_id == output_version_id
                )
            ).first()
        if producer is not None:
            raise RuntimeError("content_conflict")
        if self.get_version(output_version_id) is None:
            raise KeyError(output_version_id)
        for input_version_id in normalized_inputs.values():
            if self.get_version(input_version_id) is None:
                raise KeyError(input_version_id)
        row = {
            "id": selected_id,
            "type": operation_type,
            "output_version_id": output_version_id,
            "execution_record_id": execution_record_id,
            "parameters_json": dict(parameters or {}),
            "created_at": _now(),
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.operations).values(**row))
            for role, version_id in normalized_inputs.items():
                conn.execute(
                    insert(self.operation_inputs).values(
                        operation_id=selected_id, role=role, version_id=version_id
                    )
                )
        return self.get_operation(selected_id) or {}

    def create_activity(
        self,
        *,
        song_id: str,
        kind: str,
        details: Mapping[str, Any] | None = None,
        actor_id: str | None = None,
        operation_id: str | None = None,
        activity_id: str | None = None,
    ) -> Mapping[str, Any]:
        selected_id = activity_id or _id("activity")
        if activity_id:
            with self.engine.connect() as conn:
                existing = conn.execute(
                    select(self.activities).where(self.activities.c.id == selected_id)
                ).first()
            if existing is not None:
                current = _decode_activity(_row(existing))
                expected = {
                    "song_id": song_id,
                    "operation_id": operation_id,
                    "kind": kind,
                    "actor_id": actor_id,
                    "details": dict(details or {}),
                }
                if any(current.get(key) != value for key, value in expected.items()):
                    raise RuntimeError("content_conflict")
                return current
        row = {
            "id": selected_id,
            "song_id": song_id,
            "operation_id": operation_id,
            "kind": kind,
            "actor_id": actor_id,
            "details_json": _json(details or {}),
            "occurred_at": _iso(),
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.activities).values(**row))
        return _decode_activity(row)

    def get_version_for_asset(self, song_id: str, asset_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.versions).where(self.versions.c.work_id == song_id)
            ).all()
            links = conn.execute(
                select(self.version_assets).where(self.version_assets.c.asset_id == asset_id)
            ).all()
        link_ids = {row.version_id for row in links}
        for row in found:
            if row.id in link_ids:
                return self.get_version(row.id)
        return None

    def get_version(self, version_id: str) -> Mapping[str, Any] | None:
        from .read_models import version_rows_with_assets

        with self.engine.connect() as conn:
            rows = version_rows_with_assets(
                conn,
                versions=self.versions,
                version_lifecycle=self.version_lifecycle,
                version_assets=self.version_assets,
                assets=self.assets,
                version_ids=[version_id],
            )
        return rows.get(version_id)

    def list_versions(self, song_id: str) -> Sequence[Mapping[str, Any]]:
        """Bulk version read; one batched graph query instead of per-version N+1."""
        from .read_models import version_rows_with_assets

        with self.engine.connect() as conn:
            rows = version_rows_with_assets(
                conn,
                versions=self.versions,
                version_lifecycle=self.version_lifecycle,
                version_assets=self.version_assets,
                assets=self.assets,
                song_id=song_id,
            )
        ordered = sorted(
            rows.values(),
            key=lambda value: (str(value.get("created_at", "")), str(value.get("id", ""))),
        )
        return tuple(ordered)

    def list_version_edges(self, song_id: str) -> Sequence[Mapping[str, Any]]:
        """Version graph edges via one JOIN instead of a per-operation query."""
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(
                    self.operation_inputs.c.role,
                    self.operation_inputs.c.version_id,
                    self.operations.c.id,
                    self.operations.c.output_version_id,
                )
                .join(self.operations, self.operation_inputs.c.operation_id == self.operations.c.id)
                .join(self.versions, self.operations.c.output_version_id == self.versions.c.id)
                .where(self.versions.c.work_id == song_id)
                .order_by(self.operation_inputs.c.role)
            ).all()
        return [
            {
                "operation_id": row.id,
                "role": row.role,
                "input_version_id": row.version_id,
                "output_version_id": row.output_version_id,
            }
            for row in rows
        ]

    def version_node(self, version: Mapping[str, Any]) -> dict[str, Any]:
        input_operation_id = None
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.operations.c.id)
                .where(self.operations.c.output_version_id == version["id"])
                .order_by(self.operations.c.created_at, self.operations.c.id)
            ).first()
            if found:
                input_operation_id = found.id
        return {"version": dict(version), "input_operation_id": input_operation_id}

    def select_version(
        self, song_id: str, version_id: str, *, expected_revision: int
    ) -> Mapping[str, Any]:
        version = self.get_version(version_id)
        if version is None or version.get("song_id") != song_id:
            raise KeyError(version_id)
        now = _iso()
        with self.engine.begin() as conn:
            updated = conn.execute(
                update(self.songs)
                .where(self.songs.c.id == song_id, self.songs.c.revision == expected_revision)
                .values(
                    active_version_id=version_id,
                    revision=expected_revision + 1,
                    status="active",
                    updated_at=now,
                )
            )
            if updated.rowcount != 1:
                raise RuntimeError("revision_conflict")
        return self.get_song(song_id) or {}

    def finalize_version(self, version_id: str) -> Mapping[str, Any]:
        with self.engine.begin() as conn:
            result = conn.execute(
                update(self.version_lifecycle)
                .where(
                    self.version_lifecycle.c.version_id == version_id,
                    self.version_lifecycle.c.state == "draft",
                )
                .values(state="final", updated_at=func.now())
            )
            if result.rowcount != 1:
                raise RuntimeError("state_conflict")
        return self.get_version(version_id) or {}

    def _sql_jobs(self, conn: Any) -> Any:
        """Bind the carved connection-scoped jobs repository."""
        from .repositories.jobs_sql import SqlJobs

        return SqlJobs(conn, self.jobs)

    def create_job(
        self,
        *,
        kind: str,
        queue: str,
        payload: Mapping[str, Any],
        requested_by: str,
        idempotency_key: str,
        correlation_id: str,
        max_attempts: int = 3,
        **_: Any,
    ) -> Mapping[str, Any]:
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).create_job(
                kind=kind,
                queue=queue,
                payload=payload,
                requested_by=requested_by,
                idempotency_key=idempotency_key,
                correlation_id=correlation_id,
                max_attempts=max_attempts,
                **_,
            )

    def get_job(self, job_id: str) -> Mapping[str, Any] | None:
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).get_job(job_id)

    def list_jobs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        state: str | None = None,
        kind: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).list_jobs(
                limit=limit, cursor=cursor, state=state, kind=kind
            )

    def list_dispatchable_jobs(self, *, limit: int) -> Sequence[Mapping[str, Any]]:
        """Eligible-for-dispatch jobs, oldest first, filtered in SQL."""
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).list_dispatchable_jobs(limit=limit)

    def list_stale_running_jobs(self, *, cutoff: str, limit: int) -> Sequence[Mapping[str, Any]]:
        """Running jobs whose heartbeat lease expired, oldest first, in SQL."""
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).list_stale_running_jobs(cutoff=cutoff, limit=limit)

    def update_job(self, job_id: str, **values: Any) -> Mapping[str, Any]:
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).update_job(job_id, **values)

    def transition_job(
        self,
        job_id: str,
        *,
        expected_state: str,
        next_state: str,
        patch: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        """Atomically apply one allowed job transition."""
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).transition_job(
                job_id,
                expected_state=expected_state,
                next_state=next_state,
                patch=patch,
            )

    def claim_job(self, job_id: str) -> Mapping[str, Any] | None:
        """Claim a queued job exactly once and increment its attempt count."""
        with self.engine.begin() as conn:
            return self._sql_jobs(conn).claim_job(job_id)

    def create_analysis_artifact(
        self,
        version_id: str,
        result: Mapping[str, Any],
        operator_id: str,
        *,
        payload_uri: str | None = None,
        payload_hash: str | None = None,
    ) -> Mapping[str, Any]:
        result_json = _json(result)
        resolved_payload_hash = (
            payload_hash or hashlib.sha256(result_json.encode("utf-8")).hexdigest()
        )
        with self.engine.connect() as conn:
            existing_row = conn.execute(
                select(self.artifacts).where(self.artifacts.c.cache_key == resolved_payload_hash)
            ).first()
        if existing_row is not None:
            existing = _row(existing_row)
            expected_input_hash = result.get("content_hash")
            if (
                isinstance(expected_input_hash, str)
                and len(expected_input_hash) == 64
                and existing.get("input_audio_hash") != expected_input_hash
            ):
                raise RuntimeError("content_conflict")
            if payload_uri is not None and existing.get("payload_uri") != payload_uri:
                raise RuntimeError("content_conflict")
            return self._artifact_contract(existing, version_id, result, operator_id)
        input_hash = result.get("content_hash")
        if not isinstance(input_hash, str) or len(input_hash) != 64:
            input_hash = "0" * 64
        artifact_id = _id("artifact")
        artifact_type = "analysis.metadata"
        value = {
            "id": artifact_id,
            "cache_key": resolved_payload_hash,
            "type": artifact_type,
            "producer": "audio-platform.local-metadata",
            "model_checkpoint": "",
            "preprocessing_version": "none",
            "input_audio_hash": input_hash,
            "schema_version": "analysis.metadata/v1",
            "payload_uri": payload_uri or f"filesystem://local/artifacts/{artifact_id}.json",
            "payload_hash": resolved_payload_hash,
            "parameters_json": {},
            "created_at": _now(),
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.artifacts).values(**value))
            conn.execute(
                insert(self.version_artifacts).values(
                    version_id=version_id,
                    artifact_id=artifact_id,
                    type=artifact_type,
                    linked_at=_now(),
                )
            )
        return {
            "id": artifact_id,
            "version_id": version_id,
            "kind": artifact_type,
            "result_json": result_json,
            "created_by": operator_id,
            "created_at": _iso(value["created_at"]),
            "result": result,
        }

    def _artifact_contract(
        self,
        row: Mapping[str, Any],
        version_id: str,
        result: Mapping[str, Any],
        operator_id: str,
    ) -> dict[str, Any]:
        """Return the public artifact shape for an existing immutable row."""

        with self.engine.connect() as conn:
            linked = conn.execute(
                select(self.version_artifacts).where(
                    self.version_artifacts.c.artifact_id == row["id"],
                    self.version_artifacts.c.version_id == version_id,
                )
            ).first()
        if linked is None:
            with self.engine.begin() as conn:
                conn.execute(
                    insert(self.version_artifacts).values(
                        version_id=version_id,
                        artifact_id=row["id"],
                        type=row["type"],
                        linked_at=_now(),
                    )
                )
        return {
            "id": row["id"],
            "version_id": version_id,
            "kind": row["type"],
            "result_json": _json(result),
            "created_by": operator_id,
            "created_at": _iso(row.get("created_at"))
            if isinstance(row.get("created_at"), datetime)
            else str(row.get("created_at", "")),
            "result": dict(result),
            "payload_uri": row.get("payload_uri"),
            "payload_hash": row.get("payload_hash"),
        }

    def get_artifact(self, artifact_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.artifacts).where(self.artifacts.c.id == artifact_id)
            ).first()
            if found is None:
                return None
            link = conn.execute(
                select(self.version_artifacts).where(
                    self.version_artifacts.c.artifact_id == artifact_id
                )
            ).first()
        row = _row(found)
        return {
            "id": row["id"],
            "version_id": link.version_id if link else None,
            "kind": row["type"],
            "payload_uri": row["payload_uri"],
            "payload_hash": row["payload_hash"],
            "created_at": _iso(row["created_at"])
            if isinstance(row.get("created_at"), datetime)
            else str(row.get("created_at", "")),
        }

    def list_analysis_artifacts_for_asset(
        self, asset_id: str, *, limit: int = 100
    ) -> Sequence[Mapping[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(self.artifacts, self.version_artifacts.c.version_id)
                .join(
                    self.version_artifacts,
                    self.version_artifacts.c.artifact_id == self.artifacts.c.id,
                )
                .join(
                    self.version_assets,
                    self.version_assets.c.version_id == self.version_artifacts.c.version_id,
                )
                .where(self.version_assets.c.asset_id == asset_id)
                .order_by(self.artifacts.c.created_at.desc(), self.artifacts.c.id)
                .limit(limit)
            ).all()
        return [
            {
                **{
                    key: value for key, value in _row(row).items() if key not in {"parameters_json"}
                },
                "version_id": row.version_id,
            }
            for row in rows
        ]

    def create_upload_session(self, **values: Any) -> Mapping[str, Any]:
        now = _iso()
        row = {
            "id": values["upload_id"],
            "operator_id": values["operator_id"],
            "song_id": values["song_id"],
            "filename": values["filename"],
            "media_type": values["media_type"],
            "size_bytes": values["size_bytes"],
            "content_hash": values["content_hash"],
            "multipart": values["multipart"],
            "bucket": values.get("bucket", "reference-ingestion"),
            "object_key": values.get("object_key", ""),
            "object_uri": values.get("object_uri"),
            "multipart_upload_id": values.get("multipart_upload_id"),
            "completed_parts_json": _json(values.get("completed_parts", [])),
            "path": values["path"],
            "token_hash": values["token_hash"],
            "state": "created",
            "asset_id": None,
            "expires_at": values.get("expires_at", _iso()),
            "revision": 0,
            "created_at": now,
            "updated_at": now,
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.uploads).values(**row))
        return row

    def get_upload_session(self, upload_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(select(self.uploads).where(self.uploads.c.id == upload_id)).first()
        if not found:
            return None
        value = _row(found)
        value["completed_parts"] = _loads(value.pop("completed_parts_json", None), [])
        return value

    def rotate_upload_token(self, upload_id: str, token_hash: str) -> Mapping[str, Any]:
        with self.engine.begin() as conn:
            result = conn.execute(
                update(self.uploads)
                .where(self.uploads.c.id == upload_id)
                .values(
                    token_hash=token_hash,
                    revision=self.uploads.c.revision + 1,
                    updated_at=_iso(),
                )
            )
            if result.rowcount != 1:
                raise KeyError(upload_id)
        return self.get_upload_session(upload_id) or {}

    def mark_upload_complete(
        self, upload_id: str, completed_parts: Sequence[Mapping[str, Any]] | None = None
    ) -> None:
        with self.engine.begin() as conn:
            result = conn.execute(
                update(self.uploads)
                .where(
                    self.uploads.c.id == upload_id,
                    self.uploads.c.state.in_(["created", "uploading"]),
                )
                .values(
                    state="completed",
                    completed_parts_json=_json(completed_parts or []),
                    revision=self.uploads.c.revision + 1,
                    updated_at=_iso(),
                )
            )
            if result.rowcount != 1:
                raise RuntimeError("state_conflict")

    def mark_upload_imported(self, upload_id: str, asset_id: str) -> None:
        with self.engine.begin() as conn:
            result = conn.execute(
                update(self.uploads)
                .where(
                    self.uploads.c.id == upload_id,
                    self.uploads.c.state.in_(["completed", "complete"]),
                )
                .values(
                    state="imported",
                    asset_id=asset_id,
                    revision=self.uploads.c.revision + 1,
                    updated_at=_iso(),
                )
            )
            if result.rowcount != 1:
                raise RuntimeError("state_conflict")

    def mark_upload_expired(self, upload_id: str) -> None:
        with self.engine.begin() as conn:
            result = conn.execute(
                update(self.uploads)
                .where(
                    self.uploads.c.id == upload_id,
                    self.uploads.c.state.in_(["created", "uploading"]),
                )
                .values(
                    state="expired",
                    revision=self.uploads.c.revision + 1,
                    updated_at=_iso(),
                )
            )
            if result.rowcount != 1:
                raise RuntimeError("state_conflict")

    def record_upload_part(self, upload_id: str, part: Mapping[str, Any]) -> Mapping[str, Any]:
        session = self.get_upload_session(upload_id)
        if session is None:
            raise KeyError(upload_id)
        parts = list(session.get("completed_parts", []))
        parts = [item for item in parts if item.get("part_number") != part.get("part_number")]
        parts.append(dict(part))
        parts.sort(key=lambda item: int(item.get("part_number", 0)))
        with self.engine.begin() as conn:
            result = conn.execute(
                update(self.uploads)
                .where(
                    self.uploads.c.id == upload_id,
                    self.uploads.c.state.in_(["created", "uploading"]),
                )
                .values(
                    state="uploading",
                    completed_parts_json=_json(parts),
                    revision=self.uploads.c.revision + 1,
                    updated_at=_iso(),
                )
            )
            if result.rowcount != 1:
                raise RuntimeError("state_conflict")
        return self.get_upload_session(upload_id) or {}

    def _page(
        self, table: Table, *, limit: int, cursor: str | None = None, where: Any = None
    ) -> tuple[list[dict[str, Any]], str | None]:
        stmt = select(table).order_by(table.c.created_at, table.c.id).limit(limit + 1)
        if where is not None:
            stmt = stmt.where(where)
        if cursor:
            cursor_created_at, cursor_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    table.c.created_at > cursor_created_at,
                    and_(table.c.created_at == cursor_created_at, table.c.id > cursor_id),
                )
            )
        with self.engine.connect() as conn:
            rows = [_row(row) for row in conn.execute(stmt)]
        page = rows[:limit]
        return page, (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )

    def list_operators(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        role: str | None = None,
        disabled: bool | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        where = None
        if role:
            where = self.operators.c.role == role
        if disabled is not None:
            where = (
                (where & (self.operators.c.disabled == disabled))
                if where is not None
                else self.operators.c.disabled == disabled
            )
        return self._page(self.operators, limit=limit, cursor=cursor, where=where)

    def get_operator(self, operator_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.operators).where(self.operators.c.id == operator_id)
            ).first()
        return _row(found) if found else None

    def list_operations(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        operation_type: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = (
            select(self.operations)
            .order_by(self.operations.c.created_at, self.operations.c.id)
            .limit(limit + 1)
        )
        conditions = []
        if cursor:
            cursor_created_at, cursor_id = _decode_cursor(cursor)
            conditions.append(
                or_(
                    self.operations.c.created_at > cursor_created_at,
                    and_(
                        self.operations.c.created_at == cursor_created_at,
                        self.operations.c.id > cursor_id,
                    ),
                )
            )
        if operation_type:
            conditions.append(self.operations.c.type == operation_type)
        if song_id:
            input_song_ids = (
                select(self.operation_inputs.c.operation_id)
                .select_from(
                    self.operation_inputs.join(
                        self.versions,
                        self.operation_inputs.c.version_id == self.versions.c.id,
                    )
                )
                .where(self.versions.c.work_id == song_id)
            )
            output_song_ids = select(self.versions.c.id).where(self.versions.c.work_id == song_id)
            conditions.append(
                (self.operations.c.id.in_(input_song_ids))
                | (self.operations.c.output_version_id.in_(output_song_ids))
            )
        if conditions:
            stmt = stmt.where(*conditions)
        with self.engine.connect() as conn:
            rows = [_row(row) for row in conn.execute(stmt)]
        decoded = [self._decode_operation(row) for row in rows]
        page = decoded[:limit]
        return page, (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(decoded) > limit and page
            else None
        )

    def _decode_operation(self, row: Mapping[str, Any]) -> dict[str, Any]:
        value = dict(row)
        if isinstance(value.get("created_at"), datetime):
            value["created_at"] = _iso(value["created_at"])
        value["parameters"] = _loads(value.pop("parameters_json", None), {})
        with self.engine.connect() as conn:
            inputs = conn.execute(
                select(self.operation_inputs.c.role, self.operation_inputs.c.version_id)
                .where(self.operation_inputs.c.operation_id == value["id"])
                .order_by(self.operation_inputs.c.role)
            ).all()
        value["input_version_ids_by_role"] = {item.role: item.version_id for item in inputs}
        return value

    def get_operation(self, operation_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.operations).where(self.operations.c.id == operation_id)
            ).first()
        return self._decode_operation(_row(found)) if found else None

    def list_activities(
        self, *, limit: int, cursor: str | None = None, song_id: str
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = (
            select(self.activities)
            .where(self.activities.c.song_id == song_id)
            .order_by(self.activities.c.occurred_at, self.activities.c.id)
            .limit(limit + 1)
        )
        if cursor:
            cursor_occurred_at, cursor_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    self.activities.c.occurred_at > cursor_occurred_at,
                    and_(
                        self.activities.c.occurred_at == cursor_occurred_at,
                        self.activities.c.id > cursor_id,
                    ),
                )
            )
        with self.engine.connect() as conn:
            rows = [_decode_activity(_row(row)) for row in conn.execute(stmt)]
        page = rows[:limit]
        return page, (
            _encode_cursor(page[-1]["occurred_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )

    def get_activity(self, activity_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.activities).where(self.activities.c.id == activity_id)
            ).first()
        return _decode_activity(_row(found)) if found else None

    def create_eval_run(self, **values: Any) -> Mapping[str, Any]:
        objectives = list(values.get("objectives", ()))
        row = {
            "id": values.get("run_id", _id("eval")),
            "spec_id": values["spec_id"],
            "spec_hash": values["spec_hash"],
            "candidate": values["candidate"],
            "dataset_hash": values["dataset_hash"],
            "state": "open",
            "result_json": None,
            "passed": None,
            "created_by": values["operator_id"],
            "created_at": _iso(),
            "closed_at": None,
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.eval_runs).values(**row))
            for objective in objectives:
                conn.execute(
                    insert(self.eval_objectives).values(
                        run_id=row["id"],
                        metric_id=str(objective["metric_id"]),
                        required_coverage=int(objective.get("required_coverage", 1)),
                        required_raters=int(objective.get("required_raters", 1)),
                        threshold_json=objective.get(
                            "threshold", objective.get("threshold_json", {})
                        ),
                    )
                )
        return row

    def list_eval_runs(
        self, *, limit: int, cursor: str | None = None, state: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = select(self.eval_runs).order_by(self.eval_runs.c.created_at, self.eval_runs.c.id)
        if state:
            stmt = stmt.where(self.eval_runs.c.state == state)
        if cursor:
            cursor_created_at, cursor_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    self.eval_runs.c.created_at > cursor_created_at,
                    and_(
                        self.eval_runs.c.created_at == cursor_created_at,
                        self.eval_runs.c.id > cursor_id,
                    ),
                )
            )
        stmt = stmt.limit(limit + 1)
        with self.engine.connect() as conn:
            rows = [_decode_eval_run(_row(row)) for row in conn.execute(stmt)]
        page = rows[:limit]
        return page, (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )

    def get_eval_run(self, run_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.eval_runs).where(self.eval_runs.c.id == run_id)
            ).first()
        return _decode_eval_run(_row(found)) if found else None

    def close_eval_run(
        self,
        run_id: str,
        *,
        result: Mapping[str, Any] | None = None,
        passed: bool | None = None,
    ) -> Mapping[str, Any]:
        with self.engine.begin() as conn:
            updated = conn.execute(
                update(self.eval_runs)
                .where(self.eval_runs.c.id == run_id, self.eval_runs.c.state == "open")
                .values(
                    state="closed",
                    closed_at=_iso(),
                    result_json=_json(result) if result is not None else None,
                    passed=passed,
                )
            )
            if updated.rowcount != 1:
                current = conn.execute(
                    select(self.eval_runs.c.state).where(self.eval_runs.c.id == run_id)
                ).scalar_one_or_none()
                if current is None:
                    raise KeyError(run_id)
                raise RuntimeError("state_conflict")
        return self.get_eval_run(run_id) or {}

    def create_rating(self, **values: Any) -> Mapping[str, Any]:
        row = {
            "id": _id("rating"),
            "run_id": values["run_id"],
            "item_id": values["item_id"],
            "metric_id": values["metric_id"],
            "rater_id": values["operator_id"],
            "value_json": _json(values["value"]),
            "created_at": _iso(),
        }
        try:
            with self.engine.begin() as conn:
                conn.execute(insert(self.ratings).values(**row))
        except Exception as exc:
            # The unique (run,item,metric,rater) constraint is the durable
            # duplicate-rating guard; expose a transport-neutral conflict.
            raise RuntimeError("content_conflict") from exc
        return {**row, "value": values["value"]}

    def list_eval_objectives(self, run_id: str) -> Sequence[Mapping[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(self.eval_objectives)
                .where(self.eval_objectives.c.run_id == run_id)
                .order_by(self.eval_objectives.c.metric_id)
            ).all()
        return [
            {
                "run_id": row.run_id,
                "metric_id": row.metric_id,
                "required_coverage": row.required_coverage,
                "required_raters": row.required_raters,
                "threshold": row.threshold_json,
            }
            for row in rows
        ]

    def list_ratings(self, run_id: str) -> Sequence[Mapping[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(self.ratings)
                .where(self.ratings.c.run_id == run_id)
                .order_by(self.ratings.c.created_at, self.ratings.c.id)
            ).all()
        return [
            {
                **_row(row),
                "value": _loads(row.value_json),
            }
            for row in rows
        ]

    def _existing_after_failed_insert(self, table: Table, row_id: str) -> Any:
        """Re-read a row on a fresh connection after a failed INSERT.

        PostgreSQL aborts the whole transaction on a failed statement, so an
        idempotent re-create fallback cannot reuse the failed INSERT's
        connection: the follow-up SELECT would raise
        ``InternalError(InFailedSqlTransaction)``.  SQLite only rolls back the
        failed statement, which previously hid the divergence.  This is the
        same fresh-connection fallback ``create_song`` uses via ``get_song``.
        """

        with self.engine.connect() as fallback_conn:
            return fallback_conn.execute(select(table).where(table.c.id == row_id)).first()

    def create_qc_result(self, **values: Any) -> Mapping[str, Any]:
        row = {
            "id": str(values.get("id") or _id("qc")),
            "version_id": str(values["version_id"]),
            "checks_json": values.get("checks", values.get("checks_json", {})),
            "submitted_by": str(values["submitted_by"]),
            "created_at": values.get("created_at") or _now(),
        }
        with self.engine.begin() as conn:
            try:
                conn.execute(insert(self.qc_results).values(**row))
            except Exception as exc:
                found = self._existing_after_failed_insert(self.qc_results, row["id"])
                if found is None:
                    raise
                existing = _row(found)
                if any(
                    existing.get(key) != row[key]
                    for key in ("version_id", "checks_json", "submitted_by")
                ):
                    raise RuntimeError("content_conflict") from exc
                return {**existing, "checks": existing.pop("checks_json", {})}
        return {**row, "checks": row.pop("checks_json")}

    def get_qc_result(self, result_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.qc_results).where(self.qc_results.c.id == result_id)
            ).first()
        if found is None:
            return None
        row = _row(found)
        row["checks"] = row.pop("checks_json", {})
        return row

    def list_qc_results(
        self, *, version_id: str, limit: int, cursor: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = select(self.qc_results).where(self.qc_results.c.version_id == version_id)
        if cursor:
            created_at, result_id = _decode_cursor(cursor)
            try:
                cursor_time: Any = datetime.fromisoformat(created_at)
            except ValueError as exc:
                raise ValueError("cursor is invalid") from exc
            stmt = stmt.where(
                or_(
                    self.qc_results.c.created_at > cursor_time,
                    and_(
                        self.qc_results.c.created_at == cursor_time,
                        self.qc_results.c.id > result_id,
                    ),
                )
            )
        stmt = stmt.order_by(self.qc_results.c.created_at, self.qc_results.c.id).limit(limit + 1)
        with self.engine.connect() as conn:
            rows = []
            for found in conn.execute(stmt):
                row = _row(found)
                row["checks"] = row.pop("checks_json", {})
                rows.append(row)
        page = rows[:limit]
        return page, (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )

    def create_performer_task(self, **values: Any) -> Mapping[str, Any]:
        now = values.get("created_at") or _now()
        state = str(values.get("state") or "authorized")
        if state not in _PERFORMER_TASK_STATES:
            raise ValueError("performer task state is invalid")
        row = {
            "id": str(values.get("id") or _id("performer-task")),
            "song_id": str(values["song_id"]),
            "performer_ref": str(values["performer_ref"]),
            "rights_evidence_ref": str(values["rights_evidence_ref"]),
            "state": state,
            "due_at": values.get("due_at"),
            "revision": int(values.get("revision", 0)),
            "created_at": now,
            "updated_at": values.get("updated_at") or now,
        }
        with self.engine.begin() as conn:
            try:
                conn.execute(insert(self.performer_tasks).values(**row))
            except Exception as exc:
                found = self._existing_after_failed_insert(self.performer_tasks, row["id"])
                if found is None:
                    raise
                existing = _row(found)
                if any(
                    existing.get(key) != row[key]
                    for key in ("song_id", "performer_ref", "rights_evidence_ref")
                ):
                    raise RuntimeError("content_conflict") from exc
                return existing
        return row

    def get_performer_task(self, task_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.performer_tasks).where(self.performer_tasks.c.id == task_id)
            ).first()
        return _row(found) if found else None

    def list_performer_tasks(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        state: str | None = None,
        performer_id: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = select(self.performer_tasks)
        if song_id:
            stmt = stmt.where(self.performer_tasks.c.song_id == song_id)
        if state:
            stmt = stmt.where(self.performer_tasks.c.state == state)
        if performer_id:
            stmt = stmt.where(self.performer_tasks.c.performer_ref == performer_id)
        if cursor:
            created_at, task_id = _decode_cursor(cursor)
            try:
                cursor_time: Any = datetime.fromisoformat(created_at)
            except ValueError as exc:
                raise ValueError("cursor is invalid") from exc
            stmt = stmt.where(
                or_(
                    self.performer_tasks.c.created_at > cursor_time,
                    and_(
                        self.performer_tasks.c.created_at == cursor_time,
                        self.performer_tasks.c.id > task_id,
                    ),
                )
            )
        stmt = stmt.order_by(self.performer_tasks.c.created_at, self.performer_tasks.c.id).limit(
            limit + 1
        )
        with self.engine.connect() as conn:
            rows = [_row(row) for row in conn.execute(stmt)]
        page = rows[:limit]
        return page, (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )

    def create_performance_order(self, **values: Any) -> Mapping[str, Any]:
        now = values.get("created_at") or _now()
        state = str(values.get("state") or "not_requested")
        if state not in _PERFORMANCE_ORDER_STATES:
            raise ValueError("performance order state is invalid")
        assignments = values.get("assignments", values.get("assignments_json", []))
        if not isinstance(assignments, list):
            raise ValueError("performance order assignments must be a list")
        row = {
            "id": str(values.get("id") or _id("performance-order")),
            "version_id": str(values["version_id"]),
            "performer_task_id": values.get("performer_task_id"),
            "state": state,
            "assignments_json": assignments,
            "clone_licence_id": values.get("clone_licence_id"),
            "revision": int(values.get("revision", 0)),
            "created_by": str(values["created_by"]),
            "created_at": now,
            "updated_at": values.get("updated_at") or now,
        }
        with self.engine.begin() as conn:
            try:
                conn.execute(insert(self.performance_orders).values(**row))
            except Exception as exc:
                found = self._existing_after_failed_insert(self.performance_orders, row["id"])
                if found is None:
                    raise
                existing = _row(found)
                if any(
                    existing.get(key) != row[key]
                    for key in ("version_id", "performer_task_id", "assignments_json")
                ):
                    raise RuntimeError("content_conflict") from exc
                existing["assignments"] = existing.pop("assignments_json", [])
                return existing
        row["assignments"] = row.pop("assignments_json")
        return row

    def get_performance_order(self, order_id: str) -> Mapping[str, Any] | None:
        with self.engine.connect() as conn:
            found = conn.execute(
                select(self.performance_orders).where(self.performance_orders.c.id == order_id)
            ).first()
        if found is None:
            return None
        row = _row(found)
        row["assignments"] = row.pop("assignments_json", [])
        return row

    def list_performance_orders(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        version_id: str | None = None,
        state: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = select(self.performance_orders)
        if version_id:
            stmt = stmt.where(self.performance_orders.c.version_id == version_id)
        if state:
            if state not in _PERFORMANCE_ORDER_STATES:
                raise ValueError("performance order state is invalid")
            stmt = stmt.where(self.performance_orders.c.state == state)
        if cursor:
            created_at, order_id = _decode_cursor(cursor)
            try:
                cursor_time: Any = datetime.fromisoformat(created_at)
            except ValueError as exc:
                raise ValueError("cursor is invalid") from exc
            stmt = stmt.where(
                or_(
                    self.performance_orders.c.created_at > cursor_time,
                    and_(
                        self.performance_orders.c.created_at == cursor_time,
                        self.performance_orders.c.id > order_id,
                    ),
                )
            )
        stmt = stmt.order_by(
            self.performance_orders.c.created_at, self.performance_orders.c.id
        ).limit(limit + 1)
        with self.engine.connect() as conn:
            rows = []
            for found in conn.execute(stmt):
                row = _row(found)
                row["assignments"] = row.pop("assignments_json", [])
                rows.append(row)
        page = rows[:limit]
        return page, (
            _encode_cursor(page[-1]["created_at"], page[-1]["id"])
            if len(rows) > limit and page
            else None
        )

    def transition_performance_order(
        self, order_id: str, next_state: str, *, expected_revision: int
    ) -> Mapping[str, Any]:
        if next_state not in _PERFORMANCE_ORDER_STATES:
            raise ValueError("performance order state is invalid")
        with self.engine.begin() as conn:
            found = conn.execute(
                select(self.performance_orders).where(self.performance_orders.c.id == order_id)
            ).first()
            if found is None:
                raise KeyError("performance_order_not_found")
            current = _row(found)
            if int(current["revision"]) != expected_revision:
                raise RuntimeError("revision_conflict")
            if (
                next_state != current["state"]
                and next_state not in _PERFORMANCE_ORDER_TRANSITIONS[current["state"]]
            ):
                raise RuntimeError("invalid_transition")
            now = _now()
            result = conn.execute(
                update(self.performance_orders)
                .where(
                    and_(
                        self.performance_orders.c.id == order_id,
                        self.performance_orders.c.revision == expected_revision,
                    )
                )
                .values(state=next_state, revision=expected_revision + 1, updated_at=now)
            )
            if result.rowcount != 1:
                raise RuntimeError("revision_conflict")
            current["state"] = next_state
            current["revision"] = expected_revision + 1
            current["updated_at"] = now
            current["assignments"] = current.pop("assignments_json", [])
            return current

    def list_evidence(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        spec_id: str | None = None,
        candidate: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        stmt = select(self.eval_evidence).order_by(
            self.eval_evidence.c.created_at, self.eval_evidence.c.run_id
        )
        if spec_id:
            stmt = stmt.where(self.eval_evidence.c.spec_id == spec_id)
        if candidate:
            stmt = stmt.where(self.eval_evidence.c.candidate == candidate)
        if cursor:
            cursor_created_at, cursor_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    self.eval_evidence.c.created_at > cursor_created_at,
                    and_(
                        self.eval_evidence.c.created_at == cursor_created_at,
                        self.eval_evidence.c.run_id > cursor_id,
                    ),
                )
            )
        stmt = stmt.limit(limit + 1)
        with self.engine.connect() as conn:
            rows = [_decode_evidence(_row(row)) for row in conn.execute(stmt)]
        page = rows[:limit]
        return page, (
            _encode_cursor(page[-1]["created_at"], page[-1]["run_id"])
            if len(rows) > limit and page
            else None
        )

    def get_evidence(self, run_id: str, **filters: Any) -> Mapping[str, Any] | None:
        stmt = select(self.eval_evidence).where(self.eval_evidence.c.run_id == run_id)
        for key in ("spec_id", "spec_hash", "candidate"):
            value = filters.get(key)
            if value is not None:
                stmt = stmt.where(getattr(self.eval_evidence.c, key) == value)
        with self.engine.connect() as conn:
            found = conn.execute(stmt).first()
        return _decode_evidence(_row(found)) if found else None

    def list_benchmarks(
        self, *, limit: int, cursor: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        return [], None

    def get_benchmark(self, profile_id: str) -> Mapping[str, Any] | None:
        return None

    def list_providers(self) -> Sequence[Mapping[str, Any]]:
        return [
            {
                "provider_id": "local-media",
                "configured": True,
                "evidence_status": "not_applicable",
                "model_bindings": [],
            },
            {
                "provider_id": "synthetic-voice",
                "configured": False,
                "evidence_status": "pending_human_gate",
                "model_bindings": [],
            },
        ]

    def storage_status(self) -> Mapping[str, Any]:
        return {
            "endpoint_fingerprint": "local-filesystem",
            "asset_bucket": "local-library",
            "artifact_bucket": "local-artifacts",
            "capabilities": {
                "metadata": "ready",
                "range": "ready",
                "presign": "local-only",
                "multipart": "local-only",
            },
        }

    def list_object_references(self) -> tuple[str, ...]:
        """Return every durable object URI that must survive orphan cleanup."""

        references: set[str] = set()
        with self.engine.connect() as conn:
            for _table, column in (
                (self.assets, self.assets.c.object_uri),
                (self.artifacts, self.artifacts.c.payload_uri),
                (self.uploads, self.uploads.c.object_uri),
            ):
                rows = conn.execute(select(column)).all()
                references.update(str(row[0]) for row in rows if isinstance(row[0], str) and row[0])
        return tuple(sorted(references))

    def add_audit(
        self,
        *,
        operator_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str,
        correlation_id: str | None,
        details: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        row = {
            "id": _id("audit"),
            "operator_id": operator_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "correlation_id": correlation_id,
            "details_json": _json(details),
            "occurred_at": _iso(),
        }
        with self.engine.begin() as conn:
            conn.execute(insert(self.audit).values(**row))
        return {**row, "details": dict(details)}


class InMemoryLibraryRepository:
    """Thread-safe repository for unit tests and an offline demo profile."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.operators: dict[str, dict[str, Any]] = {}
        self.songs: dict[str, dict[str, Any]] = {}
        self.assets: dict[str, dict[str, Any]] = {}
        self.versions: dict[str, dict[str, Any]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.uploads: dict[str, dict[str, Any]] = {}
        self.activities: dict[str, dict[str, Any]] = {}
        self.artifacts: list[dict[str, Any]] = []
        self.operations: dict[str, dict[str, Any]] = {}
        self.eval_runs: dict[str, dict[str, Any]] = {}
        self.ratings: list[dict[str, Any]] = []
        self.audit_events: list[dict[str, Any]] = []
        self.eval_objectives: dict[str, list[dict[str, Any]]] = {}
        self.evidence: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        self.qc_results: dict[str, dict[str, Any]] = {}
        self.performer_tasks: dict[str, dict[str, Any]] = {}
        self.performance_orders: dict[str, dict[str, Any]] = {}

    def create_schema(self) -> None:
        return None

    def unit_of_work(self) -> Any:
        """Return the same rollback-capable boundary used by SQLAlchemy."""

        from .unit_of_work import RepositoryUnitOfWork

        return RepositoryUnitOfWork(self)

    def seed_operator(
        self, *, operator_id: str = "operator_local", handle: str = "local", role: str = "admin"
    ) -> Mapping[str, Any]:
        with self.lock:
            self.operators.setdefault(
                operator_id,
                {
                    "id": operator_id,
                    "handle": handle,
                    "display_name": "Local operator",
                    "role": role,
                    "disabled": False,
                    "revision": 0,
                    "created_at": _iso(),
                    "updated_at": _iso(),
                },
            )
            return self.operators[operator_id]

    def create_song(self, title: str, operator_id: str, **values: Any) -> Mapping[str, Any]:
        with self.lock:
            song_id = values.pop("song_id", _id("song"))
            now = _iso()
            row = {
                "id": song_id,
                "title": title,
                "status": values.pop("status", "draft"),
                "revision": 0,
                "active_version_id": None,
                "created_by": operator_id,
                "source_root": values.pop("source_root", None),
                "relative_path": values.pop("relative_path", None),
                "size_bytes": values.pop("size_bytes", None),
                "content_hash": values.pop("content_hash", None),
                "media_type": values.pop("media_type", None),
                "media_metadata": values.pop("media_metadata", {}),
                "created_at": now,
                "updated_at": now,
            }
            existing = self.songs.get(song_id)
            if existing is not None:
                if existing.get("title") != title or existing.get("created_by") != operator_id:
                    raise RuntimeError("content_conflict")
                return existing
            self.songs[song_id] = row
            return row

    def get_song(self, song_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.songs.get(song_id)

    def list_songs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        query: str | None = None,
        status: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(self.songs.values(), key=lambda item: (item["created_at"], item["id"]))
            if cursor:
                cursor_created_at, cursor_id = _decode_cursor(cursor)
                rows = [
                    row
                    for row in rows
                    if row["created_at"] > cursor_created_at
                    or (row["created_at"] == cursor_created_at and row["id"] > cursor_id)
                ]
            if query:
                rows = [row for row in rows if query.lower() in row["title"].lower()]
            if status:
                rows = [row for row in rows if row["status"] == status]
            page = rows[:limit]
            next_cursor = (
                _encode_cursor(page[-1]["created_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )
            return page, next_cursor

    def create_asset(self, **values: Any) -> Mapping[str, Any]:
        with self.lock:
            asset_id = str(values["asset_id"])
            existing = self.assets.get(asset_id)
            if existing is not None:
                comparable = {
                    key: existing.get(key)
                    for key in ("kind", "object_uri", "content_hash", "size_bytes", "media_type")
                }
                requested = {
                    "kind": values["kind"],
                    "object_uri": values["object_uri"],
                    "content_hash": values["content_hash"],
                    "size_bytes": values["size_bytes"],
                    "media_type": values["media_type"],
                }
                if comparable != requested:
                    raise RuntimeError("content_conflict")
                return existing
            row = {
                "id": asset_id,
                "kind": values["kind"],
                "object_uri": values["object_uri"],
                "content_hash": values["content_hash"],
                "size_bytes": values["size_bytes"],
                "media_type": values["media_type"],
                "sample_rate_hz": values.get("sample_rate_hz"),
                "frame_count": values.get("frame_count"),
                "source_path": values.get("source_path"),
                "metadata": values.get("metadata", {}),
                "created_by": values.get("operator_id", "operator_local"),
                "created_at": _iso(),
            }
            self.assets[row["id"]] = row
            return row

    def get_asset(self, asset_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.assets.get(asset_id)

    def create_version(
        self,
        *,
        song_id: str,
        asset_id: str,
        role: str,
        operator_id: str,
        version_id: str | None = None,
    ) -> Mapping[str, Any]:
        with self.lock:
            if song_id not in self.songs:
                raise KeyError(song_id)
            if asset_id not in self.assets:
                raise KeyError(asset_id)
            selected_id = version_id or _id("version")
            existing = self.versions.get(selected_id)
            if existing is not None:
                links = existing.get("asset_links", [])
                if existing.get("song_id") != song_id or not any(
                    link.get("role") == role and link.get("asset", {}).get("id") == asset_id
                    for link in links
                    if isinstance(link, Mapping)
                ):
                    raise RuntimeError("content_conflict")
                return existing
            version = {
                "id": selected_id,
                "song_id": song_id,
                "work_id": song_id,
                "state": "draft",
                "asset_links": [{"role": role, "asset": self.assets[asset_id]}],
                "created_at": _iso(),
            }
            self.versions[version["id"]] = version
            activity_id = _id("activity")
            self.activities[activity_id] = {
                "id": activity_id,
                "song_id": song_id,
                "operation_id": None,
                "kind": "version.created",
                "actor_id": operator_id,
                "details": {"version_id": version["id"]},
                "occurred_at": _iso(),
            }
            return version

    def create_operation(
        self,
        *,
        operation_type: str,
        output_version_id: str,
        input_version_ids_by_role: Mapping[str, str],
        parameters: Mapping[str, Any] | None = None,
        execution_record_id: str | None = None,
        operation_id: str | None = None,
    ) -> Mapping[str, Any]:
        with self.lock:
            selected_id = operation_id or _id("operation")
            normalized_inputs = dict(sorted(input_version_ids_by_role.items()))
            value = {
                "id": selected_id,
                "type": operation_type,
                "input_version_ids_by_role": normalized_inputs,
                "output_version_id": output_version_id,
                "execution_record_id": execution_record_id,
                "parameters": dict(parameters or {}),
                "created_at": _iso(),
            }
            existing = self.operations.get(selected_id)
            if existing is not None and existing != value:
                raise RuntimeError("content_conflict")
            producer = next(
                (
                    item
                    for item in self.operations.values()
                    if item.get("output_version_id") == output_version_id
                    and item.get("id") != selected_id
                ),
                None,
            )
            if producer is not None:
                raise RuntimeError("content_conflict")
            if output_version_id not in self.versions or any(
                value_id not in self.versions for value_id in normalized_inputs.values()
            ):
                raise KeyError(output_version_id)
            self.operations[selected_id] = existing or value
            return self.operations[selected_id]

    def create_activity(
        self,
        *,
        song_id: str,
        kind: str,
        details: Mapping[str, Any] | None = None,
        actor_id: str | None = None,
        operation_id: str | None = None,
        activity_id: str | None = None,
    ) -> Mapping[str, Any]:
        with self.lock:
            selected_id = activity_id or _id("activity")
            value = {
                "id": selected_id,
                "song_id": song_id,
                "operation_id": operation_id,
                "kind": kind,
                "actor_id": actor_id,
                "details": dict(details or {}),
                "occurred_at": _iso(),
            }
            existing = self.activities.get(selected_id)
            if existing is not None and existing != value:
                raise RuntimeError("content_conflict")
            self.activities[selected_id] = existing or value
            return self.activities[selected_id]

    def get_version_for_asset(self, song_id: str, asset_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return next(
                (
                    value
                    for value in self.versions.values()
                    if value["song_id"] == song_id
                    and any(link["asset"]["id"] == asset_id for link in value["asset_links"])
                ),
                None,
            )

    def get_version(self, version_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.versions.get(version_id)

    def list_versions(self, song_id: str) -> Sequence[Mapping[str, Any]]:
        with self.lock:
            return [value for value in self.versions.values() if value["song_id"] == song_id]

    def list_version_edges(self, song_id: str) -> Sequence[Mapping[str, Any]]:
        with self.lock:
            version_ids = {
                value["id"] for value in self.versions.values() if value["song_id"] == song_id
            }
            edges: list[dict[str, Any]] = []
            for operation in self.operations.values():
                if operation["output_version_id"] not in version_ids:
                    continue
                edges.extend(
                    {
                        "operation_id": operation["id"],
                        "role": role,
                        "input_version_id": input_version_id,
                        "output_version_id": operation["output_version_id"],
                    }
                    for role, input_version_id in operation["input_version_ids_by_role"].items()
                )
            return edges

    def version_node(self, version: Mapping[str, Any]) -> dict[str, Any]:
        with self.lock:
            operation = next(
                (
                    value
                    for value in self.operations.values()
                    if value["output_version_id"] == version["id"]
                ),
                None,
            )
            return {
                "version": dict(version),
                "input_operation_id": operation["id"] if operation else None,
            }

    def select_version(
        self, song_id: str, version_id: str, *, expected_revision: int
    ) -> Mapping[str, Any]:
        with self.lock:
            version = self.versions.get(version_id)
            if version is None or version.get("song_id") != song_id:
                raise KeyError(version_id)
            song = self.songs[song_id]
            if song["revision"] != expected_revision:
                raise RuntimeError("revision_conflict")
            song.update(
                active_version_id=version_id,
                revision=expected_revision + 1,
                status="active",
                updated_at=_iso(),
            )
            return song

    def finalize_version(self, version_id: str) -> Mapping[str, Any]:
        with self.lock:
            value = self.versions[version_id]
            if value["state"] != "draft":
                raise RuntimeError("state_conflict")
            value["state"] = "final"
            return value

    def create_job(
        self,
        *,
        kind: str,
        queue: str,
        payload: Mapping[str, Any],
        requested_by: str,
        idempotency_key: str,
        correlation_id: str,
        max_attempts: int = 3,
        **_: Any,
    ) -> Mapping[str, Any]:
        with self.lock:
            for job in self.jobs.values():
                if job["idempotency_key"] == idempotency_key:
                    if job["payload_hash"] != hashlib.sha256(_json(payload).encode()).hexdigest():
                        raise RuntimeError("idempotency_conflict")
                    return job
            now = _iso()
            value = {
                "id": _id("job"),
                "kind": kind,
                "queue": queue,
                # The durable row itself is the queue. ``created`` becomes
                # ``queued`` when the local executor or DB worker observes it.
                "state": "created",
                "idempotency_key": idempotency_key,
                "operation_id": None,
                "payload_hash": hashlib.sha256(_json(payload).encode()).hexdigest(),
                "payload": dict(payload),
                "result": None,
                "error_code": None,
                "error_message": None,
                "attempt_count": 0,
                "max_attempts": max_attempts,
                "correlation_id": correlation_id,
                "requested_by": requested_by,
                "cancel_requested": False,
                "progress": 0,
                "queued_at": None,
                "started_at": None,
                "finished_at": None,
                "heartbeat_at": None,
                "created_at": now,
                "updated_at": now,
            }
            self.jobs[value["id"]] = value
            return value

    def get_job(self, job_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.jobs.get(job_id)

    def list_jobs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        state: str | None = None,
        kind: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(
                self.jobs.values(), key=lambda item: (item["created_at"], item["id"]), reverse=True
            )
            if cursor:
                cursor_created_at, cursor_id = _decode_cursor(cursor)
                rows = [
                    row
                    for row in rows
                    if row["created_at"] < cursor_created_at
                    or (row["created_at"] == cursor_created_at and row["id"] > cursor_id)
                ]
            if state:
                rows = [row for row in rows if row["state"] == state]
            if kind:
                rows = [row for row in rows if row["kind"] == kind]
            page = rows[:limit]
            next_cursor = (
                _encode_cursor(page[-1]["created_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )
            return page, next_cursor

    def list_dispatchable_jobs(self, *, limit: int) -> Sequence[Mapping[str, Any]]:
        with self.lock:
            rows = [
                dict(value)
                for value in self.jobs.values()
                if value["state"] in {"created", "queued"}
            ]
            rows.sort(key=lambda item: (item["created_at"], item["id"]))
            return rows[:limit]

    def list_stale_running_jobs(self, *, cutoff: str, limit: int) -> Sequence[Mapping[str, Any]]:
        with self.lock:
            rows = [
                dict(value)
                for value in self.jobs.values()
                if value["state"] == "running"
                and value.get("heartbeat_at")
                and value["heartbeat_at"] <= cutoff
            ]
            rows.sort(key=lambda item: (item["created_at"], item["id"]))
            return rows[:limit]

    def update_job(self, job_id: str, **values: Any) -> Mapping[str, Any]:
        with self.lock:
            value = self.jobs[job_id]
            value.update(values)
            value["updated_at"] = _iso()
            return value

    def transition_job(
        self,
        job_id: str,
        *,
        expected_state: str,
        next_state: str,
        patch: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        with self.lock:
            value = self.jobs[job_id]
            current = str(value.get("state"))
            if current != expected_state:
                raise RuntimeError("state_conflict")
            _validate_job_transition(expected_state, next_state)
            value.update(dict(patch or {}), state=next_state, updated_at=_iso())
            return value

    def claim_job(self, job_id: str) -> Mapping[str, Any] | None:
        now = _iso()
        with self.lock:
            value = self.jobs[job_id]
            state = str(value.get("state"))
            if state in {"succeeded", "cancelled", "failed", "running"}:
                return None
            if state == "created":
                value["state"] = "queued"
            _validate_job_transition(str(value.get("state")), "running")
            value.update(
                state="running",
                attempt_count=int(value.get("attempt_count", 0)) + 1,
                progress=5,
                queued_at=value.get("queued_at") or now,
                started_at=now,
                heartbeat_at=now,
                updated_at=now,
            )
            return value

    def create_analysis_artifact(
        self,
        version_id: str,
        result: Mapping[str, Any],
        operator_id: str,
        *,
        payload_uri: str | None = None,
        payload_hash: str | None = None,
    ) -> Mapping[str, Any]:
        with self.lock:
            resolved_hash = payload_hash or hashlib.sha256(_json(result).encode()).hexdigest()
            for existing in self.artifacts:
                if existing.get("payload_hash") != resolved_hash:
                    continue
                if existing.get("version_id") != version_id:
                    # An immutable artifact may be linked to more than one
                    # version; retain one record per version link in this
                    # compatibility repository.
                    continue
                if existing.get("result") != dict(result):
                    raise RuntimeError("content_conflict")
                return existing
            value = {
                "id": _id("artifact"),
                "version_id": version_id,
                "kind": "analysis.metadata",
                "result": dict(result),
                "created_by": operator_id,
                "payload_uri": payload_uri,
                "payload_hash": resolved_hash,
                "created_at": _iso(),
            }
            self.artifacts.append(value)
            return value

    def get_artifact(self, artifact_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return next((value for value in self.artifacts if value.get("id") == artifact_id), None)

    def list_analysis_artifacts_for_asset(
        self, asset_id: str, *, limit: int = 100
    ) -> Sequence[Mapping[str, Any]]:
        with self.lock:
            version_ids = {
                version["id"]
                for version in self.versions.values()
                if any(link["asset"]["id"] == asset_id for link in version["asset_links"])
            }
            rows = [value for value in self.artifacts if value.get("version_id") in version_ids]
            return rows[:limit]

    def create_upload_session(self, **values: Any) -> Mapping[str, Any]:
        with self.lock:
            value = {
                "id": values["upload_id"],
                "operator_id": values["operator_id"],
                "song_id": values["song_id"],
                "filename": values["filename"],
                "media_type": values["media_type"],
                "size_bytes": values["size_bytes"],
                "content_hash": values["content_hash"],
                "multipart": values["multipart"],
                "bucket": values.get("bucket", "reference-ingestion"),
                "object_key": values.get("object_key", ""),
                "object_uri": values.get("object_uri"),
                "multipart_upload_id": values.get("multipart_upload_id"),
                "completed_parts": list(values.get("completed_parts", [])),
                "path": values["path"],
                "token_hash": values["token_hash"],
                "state": "created",
                "asset_id": None,
                "expires_at": values.get("expires_at", _iso()),
                "revision": 0,
                "created_at": _iso(),
                "updated_at": _iso(),
            }
            self.uploads[value["id"]] = value
            return value

    def get_upload_session(self, upload_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.uploads.get(upload_id)

    def rotate_upload_token(self, upload_id: str, token_hash: str) -> Mapping[str, Any]:
        with self.lock:
            value = self.uploads.get(upload_id)
            if value is None:
                raise KeyError(upload_id)
            value["token_hash"] = token_hash
            value["revision"] = int(value.get("revision", 0)) + 1
            value["updated_at"] = _iso()
            return value

    def mark_upload_complete(
        self, upload_id: str, completed_parts: Sequence[Mapping[str, Any]] | None = None
    ) -> None:
        with self.lock:
            value = self.uploads.get(upload_id)
            if value is None:
                raise KeyError(upload_id)
            if value["state"] not in {"created", "uploading"}:
                raise RuntimeError("state_conflict")
            value.update(
                state="completed",
                completed_parts=list(completed_parts or []),
                revision=value.get("revision", 0) + 1,
                updated_at=_iso(),
            )

    def mark_upload_imported(self, upload_id: str, asset_id: str) -> None:
        with self.lock:
            value = self.uploads.get(upload_id)
            if value is None:
                raise KeyError(upload_id)
            if value["state"] not in {"completed", "complete"}:
                raise RuntimeError("state_conflict")
            value.update(
                state="imported",
                asset_id=asset_id,
                revision=value.get("revision", 0) + 1,
                updated_at=_iso(),
            )

    def mark_upload_expired(self, upload_id: str) -> None:
        with self.lock:
            value = self.uploads.get(upload_id)
            if value is None:
                raise KeyError(upload_id)
            if value["state"] not in {"created", "uploading"}:
                raise RuntimeError("state_conflict")
            value.update(
                state="expired",
                revision=value.get("revision", 0) + 1,
                updated_at=_iso(),
            )

    def record_upload_part(self, upload_id: str, part: Mapping[str, Any]) -> Mapping[str, Any]:
        with self.lock:
            session = self.uploads.get(upload_id)
            if session is None:
                raise KeyError(upload_id)
            if session["state"] not in {"created", "uploading"}:
                raise RuntimeError("state_conflict")
            parts = [
                item
                for item in session.get("completed_parts", [])
                if item.get("part_number") != part.get("part_number")
            ]
            parts.append(dict(part))
            parts.sort(key=lambda item: int(item.get("part_number", 0)))
            session.update(
                state="uploading",
                completed_parts=parts,
                revision=session.get("revision", 0) + 1,
                updated_at=_iso(),
            )
            return session

    def list_operators(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        role: str | None = None,
        disabled: bool | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = list(self.operators.values())
            rows = [
                row
                for row in rows
                if (role is None or row["role"] == role)
                and (disabled is None or row["disabled"] == disabled)
            ]
            return rows[:limit], None

    def get_operator(self, operator_id: str) -> Mapping[str, Any] | None:
        return self.operators.get(operator_id)

    def list_operations(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        operation_type: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(
                self.operations.values(), key=lambda item: (item["created_at"], item["id"])
            )
            if cursor:
                cursor_created_at, cursor_id = _decode_cursor(cursor)
                rows = [
                    row
                    for row in rows
                    if row["created_at"] > cursor_created_at
                    or (row["created_at"] == cursor_created_at and row["id"] > cursor_id)
                ]
            if operation_type:
                rows = [row for row in rows if row["type"] == operation_type]
            if song_id:
                related = {
                    version["id"]
                    for version in self.versions.values()
                    if version["song_id"] == song_id
                }
                rows = [
                    row
                    for row in rows
                    if row["output_version_id"] in related
                    or any(
                        version_id in related
                        for version_id in row["input_version_ids_by_role"].values()
                    )
                ]
            page = rows[:limit]
            return page, (
                _encode_cursor(page[-1]["created_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )

    def get_operation(self, operation_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.operations.get(operation_id)

    def list_activities(
        self, *, limit: int, cursor: str | None = None, song_id: str
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(
                (value for value in self.activities.values() if value["song_id"] == song_id),
                key=lambda item: (item["occurred_at"], item["id"]),
            )
            if cursor:
                cursor_occurred_at, cursor_id = _decode_cursor(cursor)
                rows = [
                    row
                    for row in rows
                    if row["occurred_at"] > cursor_occurred_at
                    or (row["occurred_at"] == cursor_occurred_at and row["id"] > cursor_id)
                ]
            page = rows[:limit]
            return page, (
                _encode_cursor(page[-1]["occurred_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )

    def get_activity(self, activity_id: str) -> Mapping[str, Any] | None:
        return self.activities.get(activity_id)

    def create_eval_run(self, **values: Any) -> Mapping[str, Any]:
        objectives = list(values.get("objectives", ()))
        value = {
            "id": values.get("run_id", _id("eval")),
            "spec_id": values["spec_id"],
            "spec_hash": values["spec_hash"],
            "candidate": values["candidate"],
            "dataset_hash": values["dataset_hash"],
            "state": "open",
            "result": None,
            "passed": None,
            "created_by": values["operator_id"],
            "created_at": _iso(),
            "closed_at": None,
        }
        self.eval_runs[value["id"]] = value
        self.eval_objectives[value["id"]] = [dict(item) for item in objectives]
        return value

    def list_eval_runs(
        self, *, limit: int, cursor: str | None = None, state: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(
                (
                    value
                    for value in self.eval_runs.values()
                    if state is None or value["state"] == state
                ),
                key=lambda item: (item["created_at"], item["id"]),
            )
            if cursor:
                cursor_created_at, cursor_id = _decode_cursor(cursor)
                rows = [
                    row
                    for row in rows
                    if row["created_at"] > cursor_created_at
                    or (row["created_at"] == cursor_created_at and row["id"] > cursor_id)
                ]
            page = rows[:limit]
            return page, (
                _encode_cursor(page[-1]["created_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )

    def get_eval_run(self, run_id: str) -> Mapping[str, Any] | None:
        return self.eval_runs.get(run_id)

    def close_eval_run(
        self,
        run_id: str,
        *,
        result: Mapping[str, Any] | None = None,
        passed: bool | None = None,
    ) -> Mapping[str, Any]:
        value = self.eval_runs.get(run_id)
        if value is None:
            raise KeyError(run_id)
        if value.get("state") != "open":
            raise RuntimeError("state_conflict")
        value.update(
            state="closed",
            result=dict(result) if result is not None else None,
            passed=passed,
            closed_at=_iso(),
        )
        return self.eval_runs[run_id]

    def create_rating(self, **values: Any) -> Mapping[str, Any]:
        duplicate = next(
            (
                item
                for item in self.ratings
                if item["run_id"] == values["run_id"]
                and item["item_id"] == values["item_id"]
                and item["metric_id"] == values["metric_id"]
                and item["rater_id"] == values["operator_id"]
            ),
            None,
        )
        if duplicate is not None:
            raise RuntimeError("content_conflict")
        value = {
            "id": _id("rating"),
            "run_id": values["run_id"],
            "item_id": values["item_id"],
            "metric_id": values["metric_id"],
            "rater_id": values["operator_id"],
            "value": values["value"],
            "created_at": _iso(),
        }
        self.ratings.append(value)
        return value

    def create_qc_result(self, **values: Any) -> Mapping[str, Any]:
        result_id = str(values.get("id") or _id("qc"))
        value = {
            "id": result_id,
            "version_id": str(values["version_id"]),
            "checks": dict(values.get("checks", {})),
            "submitted_by": str(values["submitted_by"]),
            "created_at": values.get("created_at") or _iso(),
        }
        with self.lock:
            existing = self.qc_results.get(result_id)
            if existing is not None:
                if any(
                    existing.get(key) != value[key]
                    for key in ("version_id", "checks", "submitted_by")
                ):
                    raise RuntimeError("content_conflict")
                return existing
            self.qc_results[result_id] = value
            return value

    def get_qc_result(self, result_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.qc_results.get(result_id)

    def list_qc_results(
        self, *, version_id: str, limit: int, cursor: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(
                (item for item in self.qc_results.values() if item["version_id"] == version_id),
                key=lambda item: (str(item["created_at"]), item["id"]),
            )
            if cursor:
                created_at, result_id = _decode_cursor(cursor)
                rows = [
                    item
                    for item in rows
                    if str(item["created_at"]) > created_at
                    or (str(item["created_at"]) == created_at and item["id"] > result_id)
                ]
            page = rows[:limit]
            return page, (
                _encode_cursor(page[-1]["created_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )

    def create_performer_task(self, **values: Any) -> Mapping[str, Any]:
        task_id = str(values.get("id") or _id("performer-task"))
        now = values.get("created_at") or _iso()
        state = str(values.get("state") or "authorized")
        if state not in _PERFORMER_TASK_STATES:
            raise ValueError("performer task state is invalid")
        value = {
            "id": task_id,
            "song_id": str(values["song_id"]),
            "performer_ref": str(values["performer_ref"]),
            "rights_evidence_ref": str(values["rights_evidence_ref"]),
            "state": state,
            "due_at": values.get("due_at"),
            "revision": int(values.get("revision", 0)),
            "created_at": now,
            "updated_at": values.get("updated_at") or now,
        }
        with self.lock:
            existing = self.performer_tasks.get(task_id)
            if existing is not None:
                if any(
                    existing.get(key) != value[key]
                    for key in ("song_id", "performer_ref", "rights_evidence_ref")
                ):
                    raise RuntimeError("content_conflict")
                return existing
            self.performer_tasks[task_id] = value
            return value

    def get_performer_task(self, task_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.performer_tasks.get(task_id)

    def list_performer_tasks(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        state: str | None = None,
        performer_id: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(
                self.performer_tasks.values(),
                key=lambda item: (str(item["created_at"]), item["id"]),
            )
            if song_id:
                rows = [item for item in rows if item["song_id"] == song_id]
            if state:
                rows = [item for item in rows if item["state"] == state]
            if performer_id:
                rows = [item for item in rows if item["performer_ref"] == performer_id]
            if cursor:
                created_at, task_id = _decode_cursor(cursor)
                rows = [
                    item
                    for item in rows
                    if str(item["created_at"]) > created_at
                    or (str(item["created_at"]) == created_at and item["id"] > task_id)
                ]
            page = rows[:limit]
            return page, (
                _encode_cursor(page[-1]["created_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )

    def create_performance_order(self, **values: Any) -> Mapping[str, Any]:
        with self.lock:
            order_id = str(values.get("id") or _id("performance-order"))
            assignments = values.get("assignments", [])
            if not isinstance(assignments, list):
                raise ValueError("performance order assignments must be a list")
            state = str(values.get("state") or "not_requested")
            if state not in _PERFORMANCE_ORDER_STATES:
                raise ValueError("performance order state is invalid")
            now = values.get("created_at") or _iso()
            row = {
                "id": order_id,
                "version_id": str(values["version_id"]),
                "performer_task_id": values.get("performer_task_id"),
                "state": state,
                "assignments": assignments,
                "clone_licence_id": values.get("clone_licence_id"),
                "revision": int(values.get("revision", 0)),
                "created_by": str(values["created_by"]),
                "created_at": now,
                "updated_at": values.get("updated_at") or now,
            }
            existing = self.performance_orders.get(order_id)
            if existing is not None:
                if any(existing.get(key) != row[key] for key in ("version_id", "assignments")):
                    raise RuntimeError("content_conflict")
                return existing
            self.performance_orders[order_id] = row
            return row

    def get_performance_order(self, order_id: str) -> Mapping[str, Any] | None:
        with self.lock:
            return self.performance_orders.get(order_id)

    def list_performance_orders(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        version_id: str | None = None,
        state: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            if state and state not in _PERFORMANCE_ORDER_STATES:
                raise ValueError("performance order state is invalid")
            rows = [
                item
                for item in self.performance_orders.values()
                if (version_id is None or item["version_id"] == version_id)
                and (state is None or item["state"] == state)
            ]
            rows.sort(key=lambda item: (str(item["created_at"]), item["id"]))
            if cursor:
                created_at, order_id = _decode_cursor(cursor)
                rows = [
                    item
                    for item in rows
                    if str(item["created_at"]) > created_at
                    or (str(item["created_at"]) == created_at and item["id"] > order_id)
                ]
            page = rows[:limit]
            return page, (
                _encode_cursor(page[-1]["created_at"], page[-1]["id"])
                if len(rows) > limit and page
                else None
            )

    def transition_performance_order(
        self, order_id: str, next_state: str, *, expected_revision: int
    ) -> Mapping[str, Any]:
        with self.lock:
            if next_state not in _PERFORMANCE_ORDER_STATES:
                raise ValueError("performance order state is invalid")
            current = self.performance_orders.get(order_id)
            if current is None:
                raise KeyError("performance_order_not_found")
            if int(current["revision"]) != expected_revision:
                raise RuntimeError("revision_conflict")
            if (
                next_state != current["state"]
                and next_state not in _PERFORMANCE_ORDER_TRANSITIONS[current["state"]]
            ):
                raise RuntimeError("invalid_transition")
            current["state"] = next_state
            current["revision"] = expected_revision + 1
            current["updated_at"] = _iso()
            return current

    def list_eval_objectives(self, run_id: str) -> Sequence[Mapping[str, Any]]:
        return tuple(self.eval_objectives.get(run_id, ()))

    def list_ratings(self, run_id: str) -> Sequence[Mapping[str, Any]]:
        with self.lock:
            return tuple(item for item in self.ratings if item["run_id"] == run_id)

    def list_evidence(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        spec_id: str | None = None,
        candidate: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        with self.lock:
            rows = sorted(
                self.evidence.values(), key=lambda item: (item["created_at"], item["run_id"])
            )
            if spec_id:
                rows = [item for item in rows if item["spec_id"] == spec_id]
            if candidate:
                rows = [item for item in rows if item["candidate"] == candidate]
            if cursor:
                cursor_created_at, cursor_id = _decode_cursor(cursor)
                rows = [
                    item
                    for item in rows
                    if item["created_at"] > cursor_created_at
                    or (item["created_at"] == cursor_created_at and item["run_id"] > cursor_id)
                ]
            page = rows[:limit]
            return page, (
                _encode_cursor(page[-1]["created_at"], page[-1]["run_id"])
                if len(rows) > limit and page
                else None
            )

    def get_evidence(self, run_id: str, **filters: Any) -> Mapping[str, Any] | None:
        with self.lock:
            for row in self.evidence.values():
                if row["run_id"] != run_id:
                    continue
                if any(
                    filters.get(name) is not None and row.get(name) != filters[name]
                    for name in ("spec_id", "spec_hash", "candidate")
                ):
                    continue
                return row
        return None

    def list_benchmarks(self, **_: Any) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        return [], None

    def get_benchmark(self, profile_id: str) -> Mapping[str, Any] | None:
        return None

    def list_providers(self) -> Sequence[Mapping[str, Any]]:
        return [
            {
                "provider_id": "local-media",
                "configured": True,
                "evidence_status": "not_applicable",
                "model_bindings": [],
            },
            {
                "provider_id": "synthetic-voice",
                "configured": False,
                "evidence_status": "pending_human_gate",
                "model_bindings": [],
            },
        ]

    def storage_status(self) -> Mapping[str, Any]:
        return {
            "endpoint_fingerprint": "memory",
            "asset_bucket": "memory",
            "artifact_bucket": "memory",
            "capabilities": {
                "metadata": "ready",
                "range": "local-only",
                "presign": "local-only",
                "multipart": "local-only",
            },
        }

    def list_object_references(self) -> tuple[str, ...]:
        """Return every in-memory durable object URI used by the application."""

        with self.lock:
            values: set[str] = set()
            for row in self.assets.values():
                uri = row.get("object_uri")
                if isinstance(uri, str) and uri:
                    values.add(uri)
            for row in self.artifacts:
                uri = row.get("payload_uri")
                if isinstance(uri, str) and uri:
                    values.add(uri)
            for row in self.uploads.values():
                uri = row.get("object_uri")
                if isinstance(uri, str) and uri:
                    values.add(uri)
            return tuple(sorted(values))

    def add_audit(self, **values: Any) -> Mapping[str, Any]:
        with self.lock:
            event = {
                "id": values.get("id", _id("audit")),
                "operator_id": values.get("operator_id"),
                "action": values.get("action", ""),
                "resource_type": values.get("resource_type", ""),
                "resource_id": values.get("resource_id", ""),
                "correlation_id": values.get("correlation_id"),
                "details": dict(values.get("details", {})),
                "occurred_at": values.get("occurred_at", _iso()),
            }
            self.audit_events.append(event)
            return event
