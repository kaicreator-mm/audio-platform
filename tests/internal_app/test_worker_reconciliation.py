from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from audio_platform_worker.recovery import reconcile_jobs
from burmese_music.persistence import InMemoryLibraryRepository, SqlAlchemyLibraryRepository


@pytest.fixture(params=["sql", "memory"])
def repository(request, tmp_path):
    if request.param == "sql":
        repo = SqlAlchemyLibraryRepository(f"sqlite:///{tmp_path / 'jobs.db'}")
        repo.create_schema()
    else:
        repo = InMemoryLibraryRepository()
    repo.seed_operator()
    yield repo
    if request.param == "sql":
        repo._engine.dispose()


def _job(repository, *, max_attempts=2, suffix=""):
    return repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "version_missing"},
        requested_by="operator_local",
        idempotency_key=f"recovery-{max_attempts}-{suffix}",
        correlation_id="corr",
        max_attempts=max_attempts,
    )


def test_reconcile_requeues_stale_running_job_with_budget(repository):
    job = _job(repository)
    old = datetime.now(UTC) - timedelta(hours=1)
    repository.update_job(job["id"], state="running", attempt_count=1, heartbeat_at=old.isoformat())
    repaired = reconcile_jobs(repository, now=datetime.now(UTC), lease_seconds=60)
    assert len(repaired) == 1
    assert repaired[0]["state"] == "queued"
    assert repaired[0]["error_code"] == "worker_lost"


def test_reconcile_fails_stale_running_job_when_budget_exhausted(repository):
    job = _job(repository, max_attempts=1)
    old = datetime.now(UTC) - timedelta(hours=1)
    repository.update_job(job["id"], state="running", attempt_count=1, heartbeat_at=old.isoformat())
    repaired = reconcile_jobs(repository, now=datetime.now(UTC), lease_seconds=60)
    assert repaired[0]["state"] == "failed"
    assert repaired[0]["finished_at"]


def test_old_dispatchable_job_survives_newer_terminal_page(repository):
    old_job = _job(repository, suffix="old")
    for index in range(120):
        newer = _job(repository, suffix=f"new-{index}")
        repository.transition_job(
            newer["id"], expected_state="created", next_state="queued", patch={}
        )
        repository.transition_job(
            newer["id"], expected_state="queued", next_state="running", patch={"attempt_count": 1}
        )
        repository.transition_job(
            newer["id"],
            expected_state="running",
            next_state="succeeded",
            patch={"finished_at": datetime.now(UTC).isoformat()},
        )
    rows = repository.list_dispatchable_jobs(limit=100)
    assert [item["id"] for item in rows] == [old_job["id"]]


def test_only_stale_running_jobs_are_reconciled(repository):
    fresh = _job(repository, suffix="fresh")
    stale = _job(repository, suffix="stale")
    now = datetime.now(UTC)
    repository.update_job(
        fresh["id"],
        state="running",
        attempt_count=1,
        heartbeat_at=(now - timedelta(seconds=10)).isoformat(),
    )
    repository.update_job(
        stale["id"],
        state="running",
        attempt_count=1,
        heartbeat_at=(now - timedelta(hours=1)).isoformat(),
    )
    repaired = reconcile_jobs(repository, now=now, lease_seconds=60)
    assert [item["id"] for item in repaired] == [stale["id"]]
    assert repository.get_job(fresh["id"])["state"] == "running"
