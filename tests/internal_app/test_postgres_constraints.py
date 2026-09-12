"""P1-04: durable integrity constraints are enforced by the database.

Python-only invariant checks can silently regress; these tests prove the
CHECK constraints exist in the schema (SQLite `_define_tables` and the
PostgreSQL migration 0017) and that the database itself rejects violating
rows with IntegrityError.  The PostgreSQL migration also embeds violation
scans that fail fast on historic dirty data instead of silently repairing
it.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from burmese_music.persistence import SqlAlchemyLibraryRepository
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def repository(tmp_path):
    repo = SqlAlchemyLibraryRepository(f"sqlite:///{tmp_path / 'constraints.db'}")
    repo.create_schema()
    repo.seed_operator()
    yield repo
    repo._engine.dispose()


def _job_row(repository, **overrides):
    job = repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "version_missing"},
        requested_by="operator_local",
        idempotency_key=f"ck-{len(overrides)}",
        correlation_id="corr",
        max_attempts=2,
        **overrides,
    )
    return job


def _update(repository, table, row_id, **values):
    from sqlalchemy import update as sa_update

    with repository.engine.begin() as conn:
        conn.execute(sa_update(table).where(table.c.id == row_id).values(**values))


def test_valid_states_still_pass(repository) -> None:
    song = repository.create_song("Valid song", "operator_local")
    for status in ("draft", "active"):
        _update(repository, repository.songs, song["id"], status=status)
    job = _job_row(repository)
    for state in ("created", "queued", "running", "failed", "succeeded", "cancelled"):
        _update(repository, repository.jobs, job["id"], state=state)
    _update(repository, repository.jobs, job["id"], progress=0)
    _update(repository, repository.jobs, job["id"], progress=100)


def test_database_rejects_invalid_job_rows(repository) -> None:
    job = _job_row(repository)
    with pytest.raises(IntegrityError):
        _update(repository, repository.jobs, job["id"], state="bogus")
    with pytest.raises(IntegrityError):
        _update(repository, repository.jobs, job["id"], progress=101)
    with pytest.raises(IntegrityError):
        _update(repository, repository.jobs, job["id"], attempt_count=-1)
    with pytest.raises(IntegrityError):
        _update(repository, repository.jobs, job["id"], max_attempts=0)


def test_database_rejects_invalid_song_rows(repository) -> None:
    song = repository.create_song("Constraint song", "operator_local")
    with pytest.raises(IntegrityError):
        _update(repository, repository.songs, song["id"], status="archived")
    with pytest.raises(IntegrityError):
        _update(repository, repository.songs, song["id"], revision=-1)


def test_database_rejects_invalid_upload_rows(repository) -> None:
    song = repository.create_song("Constraint upload song", "operator_local")
    repository.create_upload_session(
        upload_id="upload_ck",
        operator_id="operator_local",
        song_id=song["id"],
        filename="ck.wav",
        media_type="audio/wav",
        size_bytes=10,
        content_hash="a" * 64,
        multipart=False,
        bucket="reference-ingestion",
        object_key="uploads/ck.wav",
        path="runtime/uploads/ck.part",
        token_hash="t" * 64,
        expires_at="2099-01-01T00:00:00+00:00",
    )
    upload = repository.get_upload_session("upload_ck")
    for state in ("created", "uploading", "completed", "imported", "expired"):
        _update(repository, repository.uploads, upload["id"], state=state)
    with pytest.raises(IntegrityError):
        _update(repository, repository.uploads, upload["id"], state="bogus")
    with pytest.raises(IntegrityError):
        _update(repository, repository.uploads, upload["id"], revision=-1)


def test_database_rejects_invalid_asset_rows(repository) -> None:
    repository.create_asset(
        asset_id="asset_ck",
        kind="audio.source",
        object_uri="s3://reference-ingestion/assets/ck.wav",
        content_hash="a" * 64,
        size_bytes=10,
        media_type="audio/wav",
        operator_id="operator_local",
    )
    with pytest.raises(IntegrityError):
        _update(repository, repository.assets, "asset_ck", size_bytes=-1)
    with pytest.raises(IntegrityError):
        _update(repository, repository.assets, "asset_ck", sample_rate_hz=-2)


def test_postgres_migration_declares_the_constraint_suite() -> None:
    """The PostgreSQL migration must keep shipping the full constraint set."""
    migration_path = (
        Path(__file__).resolve().parents[2]
        / "infra/postgres/alembic/versions/0017_integrity_constraints.py"
    )
    spec = importlib.util.spec_from_file_location("migration_0017", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    check_names = {name for _table, name, _expr in module.CHECKS}
    for required in (
        "ck_jobs_state",
        "ck_jobs_attempts_nonneg",
        "ck_jobs_max_attempts_positive",
        "ck_jobs_progress_range",
        "ck_uploads_state",
        "ck_uploads_revision_nonneg",
        "ck_songs_status",
        "ck_songs_revision_nonneg",
        "ck_assets_size_nonneg",
    ):
        assert required in check_names, f"migration is missing {required}"

    fk_pairs = {(child, column, parent) for child, column, parent, _name in module.FOREIGN_KEYS}
    for required in (
        ("songs", "active_version_id", "track_versions"),
        ("upload_sessions", "song_id", "songs"),
        ("upload_sessions", "operator_id", "operators"),
        ("jobs", "requested_by", "operators"),
        ("transform_operations", "output_version_id", "track_versions"),
        ("version_assets", "version_id", "track_versions"),
        ("eval_ratings", "run_id", "eval_runs"),
        ("performer_tasks", "song_id", "songs"),
        ("performance_orders", "version_id", "track_versions"),
    ):
        assert required in fk_pairs, f"migration is missing foreign key {required}"
