"""Durable ``harness.replay`` job handler: claim, replay, report, finish.

Follows the ``analysis.version`` execution shape (claim -> run -> finish with
the database authoritative). Idempotency and recovery:

* a job already in a terminal state is returned untouched, so an worker redelivery
  after success performs no work and writes nothing;
* a crash mid-run (process death, lost connection) leaves the row ``running``
  and the worker retries the handler: the report is a pure function of the pinned
  payloads, so the retry writes byte-identical bytes over the SAME report
  file (``<replay_id>.json``) -- never a duplicate report;
* deterministic payload violations fail the job with stable error codes;
  pin verification failures (missing/tampered snapshot) fail closed with
  ``snapshot_pin_invalid`` and never write a report;
* unexpected infrastructure errors propagate so the durable retry policy (and
  the reconciliation loop) governs recovery.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from audio_harness.aliasing import AliasResolutionError
from audio_harness.replay import ReplayRunReport, run_replay
from audio_harness.replay_job import (
    REPLAY_JOB_KIND,
    ReplayJobError,
    parse_replay_job,
    write_replay_report,
)


def write_report(report_root: Path, report: ReplayRunReport) -> Path:
    """Backward-compatible alias for the shared deterministic writer."""
    return write_replay_report(report_root, report)


def _default_settings() -> Any:
    from ..config import WorkerSettings

    return WorkerSettings.from_env()


def _default_registry() -> Any:
    from .snapshots import ReplaySnapshotSource

    return ReplaySnapshotSource(_default_settings().database_url)


def _default_report_root() -> Path:
    return Path(_default_settings().harness_replay_report_dir)


def run_harness_replay(
    service: Any,
    job_id: str,
    *,
    registry: Any | None = None,
    report_root: Path | None = None,
) -> Mapping[str, Any]:
    """Execute one durable harness replay job; returns the finished job row."""
    from burmese_music.application.errors import NotFound
    from burmese_music.application.jobs import fail_job, finish_job, project_job_progress

    job = cast(Mapping[str, Any] | None, service.get_job(job_id))
    if job is None:
        raise NotFound("job was not found")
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
            cast(Mapping[str, Any], job.get("payload")),
            default_replay_id=f"replay.{job_id}",
        )
        source = registry if registry is not None else _default_registry()
        with source.unit_of_work() as uow:
            report = run_replay(request.spec, uow)
        root = report_root if report_root is not None else _default_report_root()
        report_path = write_report(Path(root), report)
    except ReplayJobError as exc:
        return fail_job(service, job_id, code=exc.code, message=str(exc))
    except AliasResolutionError as exc:
        # Missing snapshot / hash mismatch / tampering: fail closed.
        return fail_job(
            service,
            job_id,
            code="snapshot_pin_invalid",
            message=str(exc),
        )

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


__all__ = ["REPLAY_JOB_KIND", "run_harness_replay", "write_report"]
