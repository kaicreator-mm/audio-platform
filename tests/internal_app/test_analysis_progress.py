from __future__ import annotations

from pathlib import Path

from burmese_music.application import LibraryService
from burmese_music.persistence import InMemoryLibraryRepository


class RecordingSink:
    def __init__(self, *, fail_progress: int | None = None) -> None:
        self.events: list[tuple[str, str, int, str | None]] = []
        self.fail_progress = fail_progress

    def set(
        self, job_id: str, *, state: str, progress: int, heartbeat_at: str | None = None
    ) -> None:
        self.events.append((job_id, state, progress, heartbeat_at))
        if progress == self.fail_progress:
            raise ConnectionError("simulated optional projection loss")

    def delete(self, job_id: str) -> None:
        return None


def _service(
    tmp_path: Path, sink: RecordingSink
) -> tuple[LibraryService, InMemoryLibraryRepository]:
    repository = InMemoryLibraryRepository()
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
        progress_sink=sink,
    )
    return service, repository


def test_optional_progress_sink_receives_durable_state(tmp_path: Path) -> None:
    sink = RecordingSink()
    service, repository = _service(tmp_path, sink)
    job = repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "missing"},
        requested_by="operator_local",
        idempotency_key="progress-ok",
        correlation_id="corr-progress",
        max_attempts=2,
    )
    repository.update_job(
        job["id"], state="running", attempt_count=1, progress=5, heartbeat_at="before"
    )

    updated = service.heartbeat_job(job["id"], progress=42)
    assert updated["progress"] == 42
    assert sink.events[-1][0:3] == (job["id"], "running", 42)


def test_optional_progress_sink_failure_never_changes_database_truth(tmp_path: Path) -> None:
    sink = RecordingSink(fail_progress=42)
    service, repository = _service(tmp_path, sink)
    job = repository.create_job(
        kind="analysis.version",
        queue="analysis",
        payload={"input_version_id": "missing"},
        requested_by="operator_local",
        idempotency_key="progress-fail",
        correlation_id="corr-progress",
        max_attempts=2,
    )
    repository.update_job(
        job["id"], state="running", attempt_count=1, progress=5, heartbeat_at="before"
    )

    updated = service.heartbeat_job(job["id"], progress=42)
    assert updated["state"] == "running"
    assert updated["progress"] == 42
    assert repository.get_job(job["id"])["progress"] == 42
