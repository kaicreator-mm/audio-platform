"""DB-backed executor concurrency invariants without a message broker."""

from __future__ import annotations

import threading
from datetime import UTC, datetime

import pytest
from burmese_music.persistence import InMemoryLibraryRepository, SqlAlchemyLibraryRepository


@pytest.fixture(params=["sql", "memory"])
def repository(request, tmp_path):
    if request.param == "sql":
        repo = SqlAlchemyLibraryRepository(f"sqlite:///{tmp_path / 'claim.db'}")
        repo.create_schema()
    else:
        repo = InMemoryLibraryRepository()
    yield repo
    if request.param == "sql":
        repo._engine.dispose()


def _create_job(repository, *, suffix: str = ""):
    return repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "version_missing"},
        requested_by="operator_local",
        idempotency_key=f"claim-{suffix}",
        correlation_id="corr",
        max_attempts=2,
    )


def test_concurrent_workers_claim_exactly_once(repository) -> None:
    job = _create_job(repository, suffix="race")
    barrier = threading.Barrier(2)
    claimed: list[str] = []
    lock = threading.Lock()

    def worker() -> None:
        barrier.wait()
        result = repository.claim_job(job["id"])
        if result is not None:
            with lock:
                claimed.append(str(result["id"]))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert all(not thread.is_alive() for thread in threads)
    assert claimed == [job["id"]]
    current = repository.get_job(job["id"])
    assert current["state"] == "running"
    assert current["attempt_count"] == 1


def test_terminal_job_never_regresses_from_late_worker(repository) -> None:
    job = _create_job(repository, suffix="terminal")
    repository.transition_job(job["id"], expected_state="created", next_state="queued", patch={})
    repository.transition_job(
        job["id"],
        expected_state="queued",
        next_state="running",
        patch={"attempt_count": 1, "heartbeat_at": datetime.now(UTC).isoformat()},
    )
    repository.transition_job(
        job["id"],
        expected_state="running",
        next_state="succeeded",
        patch={"finished_at": datetime.now(UTC).isoformat()},
    )
    assert repository.claim_job(job["id"]) is None
    assert repository.get_job(job["id"])["state"] == "succeeded"
    with pytest.raises(RuntimeError, match="invalid_transition"):
        repository.transition_job(
            job["id"], expected_state="succeeded", next_state="running", patch={}
        )


def test_dispatchable_selection_is_oldest_first(repository) -> None:
    first = _create_job(repository, suffix="first")
    second = _create_job(repository, suffix="second")
    rows = repository.list_dispatchable_jobs(limit=10)
    assert [row["id"] for row in rows] == [first["id"], second["id"]]
