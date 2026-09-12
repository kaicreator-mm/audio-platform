"""Database-backed worker entry point; no Redis/RQ required."""

from __future__ import annotations

import time
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from adapters.storage import build_object_store
from burmese_music.application import LibraryService
from burmese_music.persistence import SqlAlchemyLibraryRepository

from .config import WorkerSettings
from .logging import WorkerLogger
from .recovery import reconcile_jobs


def _object_store(settings: Any) -> Any:
    return build_object_store(
        data_dir=Path(settings.data_dir),
        endpoint_url=getattr(settings, "s3_endpoint_url", None),
        region=getattr(settings, "s3_region", "us-east-1"),
        access_key_id=getattr(settings, "s3_access_key_id", None),
        secret_access_key=getattr(settings, "s3_secret_access_key", None),
        ingestion_bucket=getattr(settings, "s3_ingestion_bucket", "reference-ingestion"),
        asset_bucket=getattr(settings, "s3_asset_bucket", "audio-assets"),
        artifact_bucket=getattr(settings, "s3_artifact_bucket", "audio-artifacts"),
        training_bucket=getattr(settings, "s3_training_bucket", "training-pool"),
        addressing_style=getattr(settings, "s3_addressing_style", "path"),
    )


def dispatch_job(service: LibraryService, job_id: str, logger: WorkerLogger | None = None) -> None:
    logger = logger or WorkerLogger(environment="development")
    job = cast(Mapping[str, Any], service.get_job(job_id))
    if job.get("state") == "created":
        transition = getattr(service.repository, "transition_job", None)
        if callable(transition):
            try:
                transition(
                    job_id,
                    expected_state="created",
                    next_state="queued",
                    patch={"queued_at": datetime.now(UTC).isoformat()},
                )
            except RuntimeError:
                pass
    current = cast(Mapping[str, Any], service.get_job(job_id))
    logger.emit("job.dispatch.started", job_id=job_id, details={"kind": current.get("kind")})
    kind = current.get("kind")
    if kind == "analysis.version":
        service.run_analysis(job_id)
    elif kind == "audio.canonicalize":
        service.run_canonicalization(job_id)
    elif kind == "library.scan":
        service.run_library_scan(job_id)
    elif kind == "voice.generate":
        service.run_generation(job_id)
    elif kind == "harness.replay":
        from .harness_replay import run_harness_replay

        run_harness_replay(service, job_id)
    else:
        service.fail_job(job_id, code="invalid_job_kind", message="unsupported job kind")
    finished = service.get_job(job_id)
    logger.emit("job.dispatch.finished", job_id=job_id, details={"state": finished.get("state")})


def run_job(job_id: str) -> None:
    settings = WorkerSettings.from_env()
    repository = SqlAlchemyLibraryRepository(settings.database_url)
    service = LibraryService(
        repository,
        data_dir=settings.data_dir,
        source_root=settings.music_root,
        object_store=_object_store(settings),
    )
    try:
        dispatch_job(service, job_id, WorkerLogger(environment=settings.environment))
    finally:
        close = getattr(repository, "close", None)
        if callable(close):
            close()


class DatabaseWorker:
    def __init__(self, settings: WorkerSettings | None = None) -> None:
        self.settings = settings or WorkerSettings.from_env()
        self.repository = SqlAlchemyLibraryRepository(self.settings.database_url)
        self.service = LibraryService(
            self.repository,
            data_dir=self.settings.data_dir,
            source_root=self.settings.music_root,
            object_store=_object_store(self.settings),
        )
        self.logger = WorkerLogger(environment=self.settings.environment)

    def cycle(self) -> int:
        reconcile_jobs(self.repository, lease_seconds=1200)
        finder = self.repository.list_dispatchable_jobs
        jobs = finder(limit=self.settings.batch_size)
        processed = 0
        for job in jobs:
            dispatch_job(self.service, job["id"], self.logger)
            processed += 1
        return processed

    def run_forever(self) -> None:
        while True:
            self.cycle()
            time.sleep(self.settings.poll_interval_seconds)

    def close(self) -> None:
        close = getattr(self.repository, "close", None)
        if callable(close):
            close()


def create_worker(settings: Any | None = None, container: Any | None = None) -> DatabaseWorker:
    if container is not None:
        worker = DatabaseWorker(settings=container.settings)
        worker.repository = container.service.repository
        worker.service = container.service
        return worker
    return DatabaseWorker(settings=settings)


def main() -> int:
    worker = DatabaseWorker()
    try:
        worker.run_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        worker.close()
    return 0


__all__ = ["DatabaseWorker", "create_worker", "dispatch_job", "main", "run_job"]
