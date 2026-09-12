"""P0-14: the durable ``harness.replay`` worker job.

The replay job reuses the existing durable-job infrastructure end to end --
the durable jobs table, the claim/finish transitions, database-backed dispatch in
``main.dispatch_job`` and the reconciliation loop -- so no second workflow
engine appears. Frozen here:

* the handler is idempotent: terminal states short-circuit, and a retry of
  the same payload rewrites the SAME report file with byte-identical content
  (no duplicate reports, no side effects on production assets -- the handler
  never touches the object store);
* crash recovery: a process dying mid-run leaves the row ``running``; the
  redelivered job re-executes deterministically and completes;
* fail-closed version pin: a missing snapshot fails the job with a stable
  error code and never writes a report;
* malformed payloads fail with stable codes;
* the read-only snapshot source SELECTs from the existing ops-owned
  ``harness_snapshots`` table and denies every write path.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import test_harness_replay as seed
from audio_harness import contracts as hc
from audio_harness import replay
from audio_harness.aliasing import HarnessPin, verify_pinned_snapshot
from audio_platform_worker.harness_replay import (
    ReplaySnapshotSource,
    SnapshotStoreReadOnlyError,
    parse_replay_job,
    run_harness_replay,
)
from audio_platform_worker.harness_replay import runner as replay_runner
from burmese_music.persistence import InMemoryLibraryRepository

T0 = "2026-09-12T08:00:00+00:00"


# ------------------------------------------------------------------ helpers


def _pin_payload(pin: HarnessPin) -> dict[str, Any]:
    return {
        "package_id": pin.package_id,
        "alias": pin.alias.value,
        "alias_revision": pin.alias_revision,
        "version_id": pin.version_id,
        "snapshot_id": pin.snapshot_id,
        "content_hash": pin.content_hash,
        "execution_mode": pin.execution_mode.value,
        "risk_level": pin.risk_level.value,
        "resolved_at": pin.resolved_at,
    }


def _case_payloads() -> list[dict[str, Any]]:
    fixture = json.loads(seed.CASES_FIXTURE.read_text(encoding="utf-8"))
    return list(fixture["cases"])


def _replay_payload(registry: Any, **overrides: Any) -> dict[str, Any]:
    baseline, candidate = seed.seed_pins(registry)
    payload: dict[str, Any] = {
        "package_id": seed.PKG,
        "replay_id": "replay.worker.audio-source-inspection",
        "baseline_pin": _pin_payload(baseline),
        "candidate_pin": _pin_payload(candidate),
        "cases": _case_payloads(),
    }
    payload.update(overrides)
    return payload


def _a_service() -> SimpleNamespace:
    repository = InMemoryLibraryRepository()
    return SimpleNamespace(
        repository=repository,
        get_job=repository.get_job,
        progress_sink=None,
    )


def _create_replay_job(service: Any, payload: Mapping[str, Any]) -> str:
    job = service.repository.create_job(
        kind="harness.replay",
        queue="cpu-short",
        payload=dict(payload),
        requested_by="operator_local",
        idempotency_key="replay-key-1",
        correlation_id="corr-1",
        max_attempts=3,
    )
    return str(job["id"])


# ---------------------------------------------------------- handler behavior


def test_handler_completes_and_writes_the_deterministic_report(tmp_path: Path) -> None:
    registry = seed.seed_registry()
    service = _a_service()
    job_id = _create_replay_job(service, _replay_payload(registry))

    finished = run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)

    assert finished["state"] == "succeeded"
    result = finished["result"]
    assert result["replay_id"] == "replay.worker.audio-source-inspection"
    assert result["diff_count"] == 7
    assert result["baseline_snapshot_id"] == "hsnap.replay.seed.baseline"
    assert result["candidate_snapshot_id"] == "hsnap.replay.seed.candidate"

    report_file = tmp_path / "replay.worker.audio-source-inspection.json"
    assert report_file.exists()
    report = replay.report_from_payload(json.loads(report_file.read_text("utf-8")))
    assert report.report_hash == result["report_hash"]

    # the written bytes are exactly what the framework-neutral core produces
    baseline, candidate = seed.seed_pins(registry)
    spec = replay.ReplayRunSpec(
        replay_id="replay.worker.audio-source-inspection",
        package_id=seed.PKG,
        baseline=baseline,
        candidate=candidate,
        cases=seed.seed_cases(),
    )
    with registry.unit_of_work() as uow:
        core_report = replay.run_replay(spec, uow)
    assert report_file.read_bytes() == replay.canonical_report_bytes(core_report)


def test_terminal_state_retry_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = seed.seed_registry()
    service = _a_service()
    job_id = _create_replay_job(service, _replay_payload(registry))
    first = run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)
    assert first["state"] == "succeeded"

    def no_write(root: Path, report: Any) -> Path:
        raise AssertionError("a redelivered terminal job must not write a report")

    monkeypatch.setattr(replay_runner, "write_report", no_write)
    again = run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)
    assert again["state"] == "succeeded"
    assert again["result"] == first["result"]


def test_crash_mid_run_recovers_with_one_identical_report(tmp_path: Path) -> None:
    """A crash after claim recovers through the EXISTING reconciliation loop:
    the stale running row is requeued (``worker_lost``) and the redelivered
    job re-executes deterministically -- one report file, identical bytes."""
    from audio_platform_worker.recovery import reconcile_jobs

    registry = seed.seed_registry()
    service = _a_service()
    job_id = _create_replay_job(service, _replay_payload(registry))

    real_write = replay_runner.write_report
    calls = {"n": 0}

    def crash_once(root: Path, report: Any) -> Path:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("worker process died mid-run")
        return real_write(root, report)

    replay_runner.write_report = crash_once
    try:
        with pytest.raises(RuntimeError, match="worker process died"):
            run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)
    finally:
        replay_runner.write_report = real_write

    crashed = service.get_job(job_id)
    assert crashed["state"] == "running"
    assert list(tmp_path.glob("*.json")) == []  # the crash wrote nothing durable

    # heartbeat lease expires -> reconciliation requeues for redelivery
    from datetime import UTC, datetime, timedelta

    repaired = reconcile_jobs(
        service.repository,
        now=datetime.now(UTC) + timedelta(seconds=3600),
        lease_seconds=1200,
    )
    assert [job["state"] for job in repaired] == ["queued"]
    assert service.get_job(job_id)["error_code"] == "worker_lost"

    recovered = run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)
    assert recovered["state"] == "succeeded"
    assert recovered["result"]["diff_count"] == 7
    reports = sorted(p.name for p in tmp_path.glob("*.json"))
    assert reports == ["replay.worker.audio-source-inspection.json"]


def test_missing_snapshot_fails_closed_without_a_report(tmp_path: Path) -> None:
    registry = seed.seed_registry()
    payload = _replay_payload(registry)
    payload["candidate_pin"]["snapshot_id"] = "hsnap.replay.gone"
    service = _a_service()
    job_id = _create_replay_job(service, payload)

    finished = run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)

    assert finished["state"] == "failed"
    assert finished["error_code"] == "snapshot_pin_invalid"
    assert list(tmp_path.glob("*.json")) == []


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda p: p.pop("baseline_pin"), "invalid_replay_payload"),
        (lambda p: p.update(candidate_pin={"snapshot_id": "hsnap.x"}), "invalid_replay_payload"),
        (lambda p: p.update(cases=[]), "invalid_replay_payload"),
        (lambda p: p.update(package_id="other.package"), "invalid_replay_payload"),
        (lambda p: p.update(unexpected="field"), "invalid_replay_payload"),
    ],
)
def test_malformed_payloads_fail_with_stable_codes(tmp_path: Path, mutate: Any, code: str) -> None:
    registry = seed.seed_registry()
    payload = _replay_payload(registry)
    mutate(payload)
    service = _a_service()
    job_id = _create_replay_job(service, payload)

    finished = run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)

    assert finished["state"] == "failed"
    assert finished["error_code"] == code
    assert list(tmp_path.glob("*.json")) == []


def test_parse_replay_job_defaults_the_replay_id_to_the_job() -> None:
    registry = seed.seed_registry()
    payload = _replay_payload(registry)
    payload.pop("replay_id")
    request = parse_replay_job(payload, default_replay_id="replay.job_abc123")
    assert request.replay_id == "replay.job_abc123"
    assert request.spec.cases == seed.seed_cases()


def test_handler_does_not_touch_the_object_store(tmp_path: Path) -> None:
    """The replay dry run must never produce or modify a production asset."""

    class _ExplodingStore:
        def __getattr__(self, name: str) -> Any:
            raise AssertionError(f"replay must not use the object store (.{name})")

    registry = seed.seed_registry()
    repository = InMemoryLibraryRepository()
    service = SimpleNamespace(
        repository=repository,
        get_job=repository.get_job,
        progress_sink=None,
        object_store=_ExplodingStore(),
    )
    job_id = _create_replay_job(service, _replay_payload(registry))
    finished = run_harness_replay(service, job_id, registry=registry, report_root=tmp_path)
    assert finished["state"] == "succeeded"


# ------------------------------------------------------------ dispatch wiring


def test_dispatch_routes_harness_replay_kind(monkeypatch: pytest.MonkeyPatch) -> None:
    from audio_platform_worker import main as worker_main
    from audio_platform_worker.logging import WorkerLogger

    registry = seed.seed_registry()
    service = _a_service()
    job_id = _create_replay_job(service, _replay_payload(registry))
    routed: list[str] = []

    def record(service_arg: Any, job_id_arg: str, **kwargs: Any) -> None:
        routed.append(job_id_arg)

    monkeypatch.setattr("audio_platform_worker.harness_replay.run_harness_replay", record)
    worker_main.dispatch_job(service, job_id, WorkerLogger())
    assert routed == [job_id]


def test_worker_task_wrapper_delegates_to_the_handler(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The worker wrapper resolves its own dependencies from WorkerSettings: the
    snapshot source from the durable database URL, the report root from the
    configured directory."""
    from audio_platform_worker.tasks.harness_replay import run_replay

    store, baseline, candidate = _seeded_sqlite_registry(tmp_path)
    monkeypatch.setenv("AUDIO_PLATFORM_DATABASE_URL", _source_url(store))
    monkeypatch.setenv("AUDIO_PLATFORM_HARNESS_REPLAY_REPORT_DIR", str(tmp_path / "reports"))

    service = _a_service()
    job = service.repository.create_job(
        kind="harness.replay",
        queue="cpu-short",
        payload={
            "package_id": seed.PKG,
            "replay_id": "replay.worker.via-settings",
            "baseline_pin": _pin_payload(_pin_for_snapshot(baseline)),
            "candidate_pin": _pin_payload(
                HarnessPin(
                    package_id=candidate.package_id,
                    alias=hc.AliasKind.CANDIDATE,
                    alias_revision=1,
                    version_id=candidate.version_id,
                    snapshot_id=candidate.snapshot_id,
                    content_hash=str(candidate.content_hash),
                    execution_mode=hc.ExecutionMode.RULE_AUTOMATED,
                    risk_level=hc.RiskLevel.LOW,
                    resolved_at=T0,
                )
            ),
            "cases": _case_payloads(),
        },
        requested_by="operator_local",
        idempotency_key="replay-key-2",
        correlation_id="corr-2",
        max_attempts=3,
    )
    finished = run_replay(str(job["id"]), service=service)
    assert finished is not None
    assert finished["state"] == "succeeded"
    assert finished["result"]["replay_id"] == "replay.worker.via-settings"
    report = tmp_path / "reports" / "replay.worker.via-settings.json"
    assert report.exists()
    assert finished["result"]["report_path"].endswith("replay.worker.via-settings.json")


# ------------------------------------------------- read-only snapshot source


def _seeded_sqlite_registry(
    tmp_path: Path,
) -> tuple[Any, hc.HarnessSnapshot, hc.HarnessSnapshot]:
    from audio_platform_ops_api.persistence import HarnessRegistryStore

    url = f"sqlite:///{tmp_path / 'harness-registry.db'}"
    store = HarnessRegistryStore(url)
    store.create_schema()
    baseline = seed.a_snapshot(
        "hsnap.replay.worker.baseline",
        "1.0.0",
        seed.baseline_rules(),
    )
    candidate = seed.a_snapshot(
        "hsnap.replay.worker.candidate",
        "1.1.0",
        seed.candidate_rules(),
    )
    store.create_package(
        package_id=baseline.package_id,
        display_name="Source Inspection",
        description="Recording source quality inspection.",
        depends_on=[],
        created_at=T0,
        updated_at=T0,
    )
    store.create_version(
        package_id=baseline.package_id,
        version="1.0.0",
        status="active",
        execution_mode="rule_automated",
        risk_level="low",
        primitive_ids=[p.primitive_id for p in baseline.primitives],
        created_at=T0,
        created_by="seed",
    )
    store.create_version(
        package_id=baseline.package_id,
        version="1.1.0",
        status="reviewed",
        execution_mode="rule_automated",
        risk_level="low",
        primitive_ids=[p.primitive_id for p in candidate.primitives],
        created_at=T0,
        created_by="seed",
    )
    for snapshot in (baseline, candidate):
        store.create_snapshot(
            hc.to_payload(snapshot),
            snapshot_id=snapshot.snapshot_id,
            package_id=snapshot.package_id,
            version_id=snapshot.version_id,
            compiler_version=snapshot.compiler_version,
            compiled_at=snapshot.compiled_at,
            content_hash=str(snapshot.content_hash),
        )
    return store, baseline, candidate


def _pin_for_snapshot(snapshot: hc.HarnessSnapshot) -> HarnessPin:
    return HarnessPin(
        package_id=snapshot.package_id,
        alias=hc.AliasKind.ACTIVE,
        alias_revision=1,
        version_id=snapshot.version_id,
        snapshot_id=snapshot.snapshot_id,
        content_hash=str(snapshot.content_hash),
        execution_mode=hc.ExecutionMode.RULE_AUTOMATED,
        risk_level=hc.RiskLevel.LOW,
        resolved_at=T0,
    )


def _source_url(store: Any) -> str:
    return store.engine.url.render_as_string(hide_password=False)


def test_read_only_source_selects_from_the_existing_store(tmp_path: Path) -> None:
    store, baseline, _candidate = _seeded_sqlite_registry(tmp_path)
    source = ReplaySnapshotSource(_source_url(store))

    with source.unit_of_work() as uow:
        loaded = uow.snapshots.get(baseline.snapshot_id)
    assert loaded == baseline
    assert loaded is not None and loaded.verify_integrity()

    pin = _pin_for_snapshot(baseline)
    with source.unit_of_work() as uow:
        assert verify_pinned_snapshot(uow, pin).snapshot_id == baseline.snapshot_id
        assert uow.snapshots.get("hsnap.replay.missing") is None

    # tamper the content-hash column: the read path raises the integrity alarm
    from sqlalchemy import update

    with source.engine.begin() as conn:
        conn.execute(
            update(source._table)
            .where(source._table.c.snapshot_id == baseline.snapshot_id)
            .values(content_hash="0" * 64)
        )
    from audio_harness.persistence import SnapshotIntegrityError

    with pytest.raises(SnapshotIntegrityError):
        source.load_snapshot(baseline.snapshot_id)


def test_read_only_source_denies_every_write_path(tmp_path: Path) -> None:
    store, baseline, _candidate = _seeded_sqlite_registry(tmp_path)
    source = ReplaySnapshotSource(_source_url(store))
    with source.unit_of_work() as uow:
        with pytest.raises(SnapshotStoreReadOnlyError):
            uow.snapshots.add(baseline)
        with pytest.raises(SnapshotStoreReadOnlyError):
            uow.commit()
        with pytest.raises(SnapshotStoreReadOnlyError):
            uow.rollback()
        with pytest.raises(SnapshotStoreReadOnlyError):
            uow.packages  # noqa: B018
