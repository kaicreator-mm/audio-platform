"""Database-backed local job execution.

The database row is the durable queue. The API may execute jobs in a bounded
thread pool, while an optional separate worker may poll the same rows. Handler
claim CAS makes overlapping observation safe without Redis/RQ.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from audio_harness.aliasing import AliasResolutionError
from audio_harness.replay import run_replay
from audio_harness.replay_job import ReplayJobError, parse_replay_job, write_replay_report
from burmese_music.application import LibraryService
from burmese_music.application.jobs import fail_job, finish_job, project_job_progress


def enqueue_job(request: Any, service: LibraryService, job_id: str) -> None:
    job = service.get_job(job_id)
    if job.get("state") in {"succeeded", "failed", "cancelled", "running"}:
        return
    _queue_if_created(service, job_id, job)
    request.app.state.container.submit(dispatch_job, request.app.state.container, job_id)


def recover_pending(container: Any, *, limit: int = 100) -> int:
    """Submit persisted created/queued rows after an API restart."""
    finder = getattr(container.repository, "list_dispatchable_jobs", None)
    if not callable(finder):
        return 0
    # The repository protocol is duck-typed; the finder returns job rows.
    jobs: Any = finder(limit=limit)
    submitted = 0
    for job in jobs:
        container.submit(dispatch_job, container, job["id"])
        submitted += 1
    return submitted


def _run_harness_replay(container: Any, job_id: str) -> Mapping[str, Any]:
    """Run replay without importing another app package.

    The Ops API owns the Harness registry composition root, so it can reuse its
    bound read interface. The worker keeps an independent read-only binding for
    deployments that choose a separate process.
    """
    service = container.service
    job = cast(Mapping[str, Any] | None, service.get_job(job_id))
    if job is None:
        raise KeyError(job_id)
    if job.get("state") in {"succeeded", "cancelled"}:
        return job

    claim = getattr(service.repository, "claim_job", None)
    if callable(claim):
        claimed = cast(Mapping[str, Any] | None, claim(job_id))
        if claimed is None:
            return cast(Mapping[str, Any], service.repository.get_job(job_id) or job)
        job = claimed
    project_job_progress(service, job_id, job)

    try:
        request = parse_replay_job(
            cast(Mapping[str, Any], job.get("payload")), default_replay_id=f"replay.{job_id}"
        )
        with container.harness.unit_of_work() as uow:
            report = run_replay(request.spec, uow)
        report_root = Path(container.settings.harness_replay_report_dir)
        report_path = write_replay_report(report_root, report)
    except ReplayJobError as exc:
        return fail_job(service, job_id, code=exc.code, message=str(exc))
    except AliasResolutionError as exc:
        return fail_job(service, job_id, code="snapshot_pin_invalid", message=str(exc))

    return finish_job(
        service,
        job_id,
        next_state="succeeded",
        progress=100,
        result={
            "replay_id": report.replay_id,
            "report_path": str(report_path),
            "report_hash": report.report_hash,
            "case_set_hash": report.case_set_hash,
            "diff_count": len(report.diffs),
            "baseline_snapshot_id": report.baseline.snapshot_id,
            "candidate_snapshot_id": report.candidate.snapshot_id,
        },
    )


def dispatch_job(container: Any, job_id: str) -> None:
    service = container.service
    try:
        job = cast(Mapping[str, Any], service.get_job(job_id))
        _queue_if_created(service, job_id, job)
        job = cast(Mapping[str, Any], service.get_job(job_id))
        kind = job.get("kind")
        if kind == "analysis.version":
            service.run_analysis(job_id)
        elif kind == "audio.canonicalize":
            service.run_canonicalization(job_id)
        elif kind == "library.scan":
            service.run_library_scan(job_id)
        elif kind == "voice.generate":
            service.run_generation(job_id)
        elif kind == "harness.replay":
            _run_harness_replay(container, job_id)
        else:
            service.fail_job(job_id, code="invalid_job_kind", message="unsupported job kind")
    except Exception as exc:
        try:
            service.fail_job(job_id, code="handler_failed", message=str(exc))
        except Exception:
            return


def _queue_if_created(service: LibraryService, job_id: str, job: Mapping[str, Any]) -> None:
    if job.get("state") != "created":
        return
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


__all__ = ["dispatch_job", "enqueue_job", "recover_pending"]
