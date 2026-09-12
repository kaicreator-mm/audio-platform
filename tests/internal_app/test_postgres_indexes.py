"""P1-05: queue and read-path indexes are declared and used.

Indexes are derived from the queries that actually run (dispatch/stale job
selection, song<->version and asset<->version paths, activity timeline, eval
and performance lists).  These tests assert the PostgreSQL migration 0018
still ships the full suite, that the local SQLite profile creates the same
indexes, and that representative query shapes are served by an index in the
SQLite query planner (recorded as evidence on the local profile; real
PostgreSQL EXPLAIN is exercised by the P1-07 integration profile).
"""

from __future__ import annotations

import importlib.util
from datetime import UTC, datetime
from pathlib import Path

import pytest
from burmese_music.persistence import SqlAlchemyLibraryRepository
from sqlalchemy import text

REQUIRED_INDEXES = {
    "ix_jobs_dispatchable",
    "ix_jobs_stale_running",
    "ix_jobs_created",
    "ix_versions_work",
    "ix_version_assets_asset",
    "ix_activities_song",
    "ix_eval_ratings_run",
    "ix_eval_runs_state",
    "ix_performer_tasks_song",
    "ix_performance_orders_version",
}


@pytest.fixture
def repository(tmp_path):
    repo = SqlAlchemyLibraryRepository(f"sqlite:///{tmp_path / 'indexes.db'}")
    repo.create_schema()
    repo.seed_operator()
    yield repo
    repo._engine.dispose()


def test_sqlite_profile_creates_the_declared_indexes(repository) -> None:
    with repository.engine.connect() as conn:
        names = {
            row[1]
            for table in (
                "jobs",
                "track_versions",
                "version_assets",
                "activities",
                "eval_ratings",
                "eval_runs",
                "performer_tasks",
                "performance_orders",
            )
            for row in conn.execute(text(f"PRAGMA index_list({table!r})"))
        }
    assert REQUIRED_INDEXES <= names


def test_postgres_migration_declares_the_index_suite() -> None:
    migration_path = (
        Path(__file__).resolve().parents[2]
        / "infra/postgres/alembic/versions/0018_read_path_indexes.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0018", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    declared = {name for name, _table, _columns in module.INDEXES}
    assert REQUIRED_INDEXES <= declared


def test_dispatch_query_shape_uses_the_index(repository) -> None:
    repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "v"},
        requested_by="operator_local",
        idempotency_key="ix-dispatch",
        correlation_id="corr",
        max_attempts=2,
    )
    with repository.engine.connect() as conn:
        plan = conn.execute(
            text(
                "EXPLAIN QUERY PLAN SELECT * FROM jobs "
                "WHERE state IN ('created','queued') "
                "ORDER BY created_at, id LIMIT 10"
            )
        ).fetchall()
    rendered = " ".join(str(row[3]) for row in plan)
    assert "ix_jobs_dispatchable" in rendered, rendered


def test_stale_running_query_shape_uses_the_index(repository) -> None:
    with repository.engine.connect() as conn:
        plan = conn.execute(
            text(
                "EXPLAIN QUERY PLAN SELECT * FROM jobs "
                "WHERE state = 'running' AND heartbeat_at <= :cutoff LIMIT 10"
            ),
            {"cutoff": datetime.now(UTC).isoformat()},
        ).fetchall()
    rendered = " ".join(str(row[3]) for row in plan)
    assert "ix_jobs_stale_running" in rendered, rendered


def test_song_versions_query_shape_uses_the_index(repository) -> None:
    repository.create_song("Indexed song", "operator_local")
    with repository.engine.connect() as conn:
        plan = conn.execute(
            text(
                "EXPLAIN QUERY PLAN SELECT * FROM track_versions "
                "WHERE work_id = :song_id ORDER BY created_at, id"
            ),
            {"song_id": "song_1"},
        ).fetchall()
    rendered = " ".join(str(row[3]) for row in plan)
    assert "ix_versions_work" in rendered, rendered
