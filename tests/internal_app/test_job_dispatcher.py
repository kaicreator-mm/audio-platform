"""Standalone DB worker polling behavior."""

from __future__ import annotations

from types import SimpleNamespace

from audio_platform_worker.main import DatabaseWorker
from burmese_music.persistence import InMemoryLibraryRepository


def _job(repository, suffix: str):
    return repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "missing"},
        requested_by="operator_local",
        idempotency_key=f"worker-cycle-{suffix}",
        correlation_id="corr",
        max_attempts=2,
    )


def test_database_worker_cycle_observes_durable_jobs_oldest_first(monkeypatch) -> None:
    repository = InMemoryLibraryRepository()
    first = _job(repository, "one")
    second = _job(repository, "two")
    seen: list[str] = []

    import audio_platform_worker.main as module

    monkeypatch.setattr(
        module, "dispatch_job", lambda _service, job_id, _logger=None: seen.append(job_id)
    )
    worker = object.__new__(DatabaseWorker)
    worker.repository = repository
    worker.service = SimpleNamespace()
    worker.logger = None
    worker.settings = SimpleNamespace(batch_size=100)

    assert worker.cycle() == 2
    assert seen == [first["id"], second["id"]]


def test_database_worker_cycle_is_idle_without_jobs(monkeypatch) -> None:
    repository = InMemoryLibraryRepository()
    import audio_platform_worker.main as module

    monkeypatch.setattr(
        module,
        "dispatch_job",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("should not execute")),
    )
    worker = object.__new__(DatabaseWorker)
    worker.repository = repository
    worker.service = SimpleNamespace()
    worker.logger = None
    worker.settings = SimpleNamespace(batch_size=100)
    assert worker.cycle() == 0
