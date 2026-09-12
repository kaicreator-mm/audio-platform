"""P1-07: real PostgreSQL integration profile for persistence correctness.

Fast SQLite mechanics cannot stand in for the authoritative PostgreSQL
evidence.  This module runs only when ``AUDIO_PLATFORM_TEST_DATABASE_URL`` is
explicitly provided (e.g. the local throwaway container used by the v1.2
rehearsal):

    AUDIO_PLATFORM_TEST_DATABASE_URL=postgresql+psycopg://... \
        uv run pytest tests/internal_app/test_postgresql_integration.py -q

Without the variable, the module skips so developer fast runs stay green and a
missing PostgreSQL can never masquerade as a passed PostgreSQL gate.  The test
database is isolated and cleanable: every row written here carries the
``pg_int_`` id prefix and the module teardown removes them.

Covered evidence: fresh migrations to head, canonical schema drift check
(columns/FKs/CHECKs/indexes), FK and CHECK enforcement, UoW concurrency,
upload CAS, database claim races and worker reconciliation.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from burmese_music.persistence import SqlAlchemyLibraryRepository
from sqlalchemy.exc import IntegrityError

ROOT = Path(__file__).resolve().parents[2]
TEST_URL = os.environ.get("AUDIO_PLATFORM_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    TEST_URL is None,
    reason="AUDIO_PLATFORM_TEST_DATABASE_URL not set; PostgreSQL gate not configured",
)

PREFIX = "pg_int_"

# Table -> key column for row cleanup (composite-key tables use a prefix column).
CLEANUP_TABLES: dict[str, str] = {
    "upload_sessions": "id",
    "performance_orders": "id",
    "performer_tasks": "id",
    "qc_results": "id",
    "eval_ratings": "id",
    "eval_evidence_bindings": "run_id",
    "eval_objectives": "run_id",
    "eval_runs": "id",
    "version_artifacts": "version_id",
    "artifact_blobs": "id",
    "operation_inputs": "operation_id",
    "transform_operations": "id",
    "version_lifecycle": "version_id",
    "version_assets": "version_id",
    "track_versions": "id",
    "activities": "id",
    "jobs": "id",
    "songs": "id",
    "assets": "id",
}


def _migrate() -> None:
    env = dict(os.environ)
    env["AUDIO_PLATFORM_DATABASE_URL"] = str(TEST_URL)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.fixture(scope="module", autouse=True)
def migrated_database() -> Any:
    _migrate()
    yield


@pytest.fixture(autouse=True)
def clean_rows() -> Any:
    """Isolate tests: remove every module-created row after each test."""
    yield
    engine = sa.create_engine(str(TEST_URL))
    with engine.begin() as conn:
        for table, key_column in CLEANUP_TABLES.items():
            conn.execute(sa.text(f"DELETE FROM {table} WHERE {key_column} LIKE '{PREFIX}%'"))
        # create_job derives deterministic ``job_<hash>`` ids from the
        # idempotency key; those are also module-owned rows.
        conn.execute(sa.text("DELETE FROM jobs WHERE id LIKE 'job\\_%'"))
    engine.dispose()


@pytest.fixture
def repository():
    repo = SqlAlchemyLibraryRepository(str(TEST_URL))
    yield repo
    repo.engine.dispose()


def test_migrations_reach_head() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "current"],
        cwd=ROOT,
        env={**os.environ, "AUDIO_PLATFORM_DATABASE_URL": str(TEST_URL)},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "0021_standalone_job_runtime (head)" in result.stdout


def test_canonical_schema_has_no_drift_on_postgresql() -> None:
    spec = importlib.util.spec_from_file_location(
        "schema_check", str(ROOT / "scripts/check_internal_app_schema.py")
    )
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    engine = sa.create_engine(str(TEST_URL))
    findings = checker.compare(
        checker.canonical_contract(), checker.reflect_schema(engine), ignore_fks=False
    )
    engine.dispose()
    assert findings == [], "\n".join(findings)


def test_foreign_key_rejects_orphan_upload_song(repository) -> None:
    with pytest.raises(IntegrityError):
        repository.create_upload_session(
            upload_id=f"{PREFIX}upload_orphan",
            operator_id="operator_local",
            song_id=f"{PREFIX}no_such_song",
            filename="orphan.wav",
            media_type="audio/wav",
            size_bytes=10,
            content_hash="a" * 64,
            multipart=False,
            bucket="reference-ingestion",
            object_key="uploads/orphan.wav",
            path="runtime/uploads/orphan.part",
            token_hash="t" * 64,
            expires_at="2099-01-01T00:00:00+00:00",
        )


def test_check_constraint_rejects_invalid_job_state(repository) -> None:
    repository.seed_operator()
    with pytest.raises(IntegrityError):
        with repository.engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO jobs (id, kind, queue, state, idempotency_key, payload_hash,"
                    " payload_json, attempt_count, max_attempts, correlation_id, requested_by,"
                    " cancel_requested, progress, created_at, updated_at)"
                    " VALUES (:id, 'analysis.version', 'analysis', 'bogus', :key,"
                    " '0000000000000000000000000000000000000000000000000000000000000000',"
                    " '{}', 0, 1, 'corr', 'operator_local', false, 0, now(), now())"
                ),
                {"id": f"{PREFIX}job_check", "key": f"{PREFIX}ck-job"},
            )
    # A legal row can be created but progress outside 0..100 is rejected.
    job_id = f"{PREFIX}job_ok"
    with repository.engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO jobs (id, kind, queue, state, idempotency_key, payload_hash,"
                " payload_json, attempt_count, max_attempts, correlation_id, requested_by,"
                " cancel_requested, progress, created_at, updated_at)"
                " VALUES (:id, 'analysis.version', 'analysis', 'created', :key,"
                " '0000000000000000000000000000000000000000000000000000000000000000',"
                " '{}', 0, 1, 'corr', 'operator_local', false, 0, now(), now())"
            ),
            {"id": job_id, "key": f"{PREFIX}ck-job-ok"},
        )
    with pytest.raises(IntegrityError):
        with repository.engine.begin() as conn:
            conn.execute(sa.text("UPDATE jobs SET progress = 101 WHERE id = :id"), {"id": job_id})
    with repository.engine.begin() as conn:
        conn.execute(sa.text("DELETE FROM jobs WHERE id = :id"), {"id": job_id})


def test_uow_concurrent_rollback_does_not_bleed_across_postgresql():
    repository = SqlAlchemyLibraryRepository(str(TEST_URL))
    repository.seed_operator()
    a_entered = threading.Event()
    b_entered = threading.Event()
    a_rolled_back = threading.Event()
    results: dict[str, Any] = {}
    errors: list[BaseException] = []

    def thread_a() -> None:
        try:
            with repository.unit_of_work() as uow:
                a_entered.set()
                assert b_entered.wait(timeout=20)
                uow.songs.add(
                    {"id": f"{PREFIX}a_song", "title": "from A", "created_by": "operator_local"}
                )
                uow.rollback()
            a_rolled_back.set()
            results["a"] = repository.get_song(f"{PREFIX}a_song")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    def thread_b() -> None:
        try:
            assert a_entered.wait(timeout=20)
            with repository.unit_of_work() as uow:
                b_entered.set()
                assert a_rolled_back.wait(timeout=20)
                uow.songs.add(
                    {"id": f"{PREFIX}b_song", "title": "from B", "created_by": "operator_local"}
                )
                uow.commit()
            results["b"] = repository.get_song(f"{PREFIX}b_song")
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    a = threading.Thread(target=thread_a)
    b = threading.Thread(target=thread_b)
    a.start()
    b.start()
    a.join(timeout=30)
    b.join(timeout=30)
    assert not a.is_alive() and not b.is_alive()
    assert not errors, errors
    assert results["a"] is None
    assert results["b"] is not None and results["b"]["id"] == f"{PREFIX}b_song"
    repository.engine.dispose()


def test_upload_cas_rejects_duplicate_completion(repository) -> None:
    repository.seed_operator()
    song = repository.create_song(f"{PREFIX}cas_song", "operator_local")
    repository.create_upload_session(
        upload_id=f"{PREFIX}upload_cas",
        operator_id="operator_local",
        song_id=song["id"],
        filename="cas.wav",
        media_type="audio/wav",
        size_bytes=10,
        content_hash="b" * 64,
        multipart=False,
        bucket="reference-ingestion",
        object_key="uploads/cas.wav",
        path="runtime/uploads/cas.part",
        token_hash="t" * 64,
        expires_at="2099-01-01T00:00:00+00:00",
    )
    repository.mark_upload_complete(f"{PREFIX}upload_cas", [])
    # The duplicate completion is a conditional UPDATE that matches zero rows.
    with pytest.raises(RuntimeError, match="state_conflict"):
        repository.mark_upload_complete(f"{PREFIX}upload_cas", [])
    assert repository.get_upload_session(f"{PREFIX}upload_cas")["state"] == "completed"


def test_database_claim_race_on_postgresql_only_one_worker(repository) -> None:
    repository.seed_operator()
    job = repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "version_missing"},
        requested_by="operator_local",
        idempotency_key=f"{PREFIX}claim-race-job",
        correlation_id="corr",
        max_attempts=2,
    )
    barrier = threading.Barrier(2)
    claimed: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        barrier.wait()
        result = repository.claim_job(str(job["id"]))
        if result is not None:
            with lock:
                claimed.append(str(result["id"]))

    a = threading.Thread(target=worker)
    b = threading.Thread(target=worker)
    a.start()
    b.start()
    a.join(timeout=20)
    b.join(timeout=20)
    assert not a.is_alive() and not b.is_alive()
    assert claimed == [str(job["id"])]
    current = repository.get_job(str(job["id"]))
    assert current is not None and current["state"] == "running"


def test_worker_reconciliation_requeues_stale_running(repository) -> None:
    import importlib.util as _u

    spec = _u.spec_from_file_location(
        "recovery", str(ROOT / "apps/worker/src/audio_platform_worker/recovery.py")
    )
    assert spec is not None and spec.loader is not None
    recovery = _u.module_from_spec(spec)
    spec.loader.exec_module(recovery)
    repository.seed_operator()
    job_id = f"{PREFIX}job_stale"
    old_heartbeat = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    with repository.engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO jobs (id, kind, queue, state, idempotency_key, payload_hash,"
                " payload_json, attempt_count, max_attempts, correlation_id, requested_by,"
                " cancel_requested, progress, heartbeat_at, created_at, updated_at)"
                " VALUES (:id, 'analysis.version', 'analysis', 'running', :key,"
                " '0000000000000000000000000000000000000000000000000000000000000000',"
                " '{}', 1, 2, 'corr', 'operator_local', false, 5, :heartbeat, now(), now())"
            ),
            {"id": job_id, "key": f"{PREFIX}stale-job", "heartbeat": old_heartbeat},
        )
    repaired = recovery.reconcile_jobs(repository, now=datetime.now(UTC), lease_seconds=60)
    assert [item["id"] for item in repaired] == [job_id]
    assert repository.get_job(job_id)["state"] == "queued"



def test_worker_restart_preserves_durable_pending_job() -> None:
    """A fresh worker process view must discover the durable pending job."""
    first = SqlAlchemyLibraryRepository(str(TEST_URL))
    first.seed_operator()
    job = first.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "version_missing"},
        requested_by="operator_local",
        idempotency_key=f"{PREFIX}restart-job",
        correlation_id="corr",
        max_attempts=2,
    )
    first.engine.dispose()

    second = SqlAlchemyLibraryRepository(str(TEST_URL))
    pending = second.list_dispatchable_jobs(limit=20)
    assert [item["id"] for item in pending] == [job["id"]]
    claimed = second.claim_job(str(job["id"]))
    assert claimed is not None
    assert claimed["state"] == "running"
    assert second.claim_job(str(job["id"])) is None
    second.engine.dispose()


def test_database_queue_needs_no_redis_contract() -> None:
    """The PostgreSQL optional backend uses the same DB-backed queue contract."""
    repository = SqlAlchemyLibraryRepository(str(TEST_URL))
    repository.seed_operator()
    job = repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "version_missing"},
        requested_by="operator_local",
        idempotency_key=f"{PREFIX}db-queue-job",
        correlation_id="corr",
        max_attempts=2,
    )
    current = repository.get_job(str(job["id"]))
    assert current is not None and current["state"] == "created"
    assert "rq_job_id" not in current
    assert "dispatch_owner" not in current
    assert "dispatch_lease_at" not in current
    repository.engine.dispose()
