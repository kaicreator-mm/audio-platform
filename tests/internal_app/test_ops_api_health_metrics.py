"""Tests for liveness, readiness, health and operational metrics endpoints."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_container, build_test_container
from audio_platform_ops_api.settings import Settings
from fastapi.testclient import TestClient

TOKEN = "t" * 32


def _client(tmp_path: Any, *, real: bool = False) -> TestClient:
    settings = Settings(
        database_url="sqlite:///" + str(tmp_path / "db.sqlite3") if real else "sqlite://",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    if real:
        container = build_container(settings)
        container.repository.create_schema()
        container.repository.seed_operator()
    else:
        container = build_test_container(settings)
    return TestClient(build_app(container.settings, container))


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def test_live_is_public_and_never_probes(tmp_path):
    with _client(tmp_path) as client:
        response = client.get("/api/system/live")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_ready_is_public_and_reports_dependency_state(tmp_path):
    with _client(tmp_path) as client:
        response = client.get("/api/system/ready")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] in {"ready", "degraded"}
        assert set(body["dependencies"]) == {"database", "object_storage", "worker"}


def test_health_requires_operator_token(tmp_path):
    with _client(tmp_path) as client:
        assert client.get("/api/system/health").status_code == 401


def test_health_includes_revision_and_job_counters_with_real_repository(tmp_path):
    with _client(tmp_path, real=True) as client:
        response = client.get("/api/system/health", headers=_auth())
        assert response.status_code == 200
        body = response.json()
        assert body["status"] in {"ready", "degraded"}
        assert "revision" in body
        assert body["revision"]["service"] == "1.0.0"
        # Schema was created directly (no alembic migration in this fixture).
        assert body["revision"]["schema_revision"] is None
        assert "metrics" in body
        assert body["metrics"] == {
            "created": 0,
            "queued": 0,
            "running": 0,
            "succeeded": 0,
            "failed": 0,
            "cancelled": 0,
            "attempts_total": 0,
            "retries_inflight": 0,
            "stale_running": 0,
        }


def test_metrics_reflects_durable_job_state(tmp_path):
    with _client(tmp_path, real=True) as client:
        container = client.app.state.container

        _created = container.repository.create_job(
            kind="analysis.version",
            queue="analysis",
            payload={},
            requested_by="operator_local",
            idempotency_key="job-created",
            correlation_id="c1",
        )
        queued = container.repository.create_job(
            kind="analysis.version",
            queue="analysis",
            payload={},
            requested_by="operator_local",
            idempotency_key="job-queued",
            correlation_id="c2",
        )
        container.repository.transition_job(
            queued["id"], expected_state="created", next_state="queued", patch={"attempt_count": 1}
        )
        running = container.repository.create_job(
            kind="analysis.version",
            queue="analysis",
            payload={},
            requested_by="operator_local",
            idempotency_key="job-running",
            correlation_id="c3",
        )
        container.repository.transition_job(
            running["id"], expected_state="created", next_state="queued"
        )
        claimed = container.repository.claim_job(running["id"])
        assert claimed is not None
        stale_heartbeat = (datetime.now(UTC) - timedelta(seconds=3000)).isoformat()
        container.repository.update_job(running["id"], heartbeat_at=stale_heartbeat)
        failed = container.repository.create_job(
            kind="analysis.version",
            queue="analysis",
            payload={},
            requested_by="operator_local",
            idempotency_key="job-failed",
            correlation_id="c4",
        )
        container.repository.transition_job(
            failed["id"], expected_state="created", next_state="queued"
        )
        container.repository.transition_job(
            failed["id"], expected_state="queued", next_state="running"
        )
        container.repository.transition_job(
            failed["id"], expected_state="running", next_state="failed"
        )

        metrics = client.get("/api/system/metrics", headers=_auth()).json()
        assert metrics["revision"]["service"] == "1.0.0"
        jobs = metrics["jobs"]
        assert jobs["created"] == 1
        assert jobs["queued"] == 1
        assert jobs["running"] == 1
        assert jobs["failed"] == 1
        assert jobs["retries_inflight"] == 1
        assert jobs["stale_running"] == 1
        assert jobs["attempts_total"] >= 1


def test_health_returns_503_when_database_is_degraded(tmp_path, monkeypatch):
    settings = Settings(
        database_url="sqlite://",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)

    class BrokenEngine:
        def connect(self):
            raise OSError("database unavailable")

    container.repository.engine = BrokenEngine()
    with TestClient(build_app(container.settings, container)) as client:
        ready = client.get("/api/system/ready")
        assert ready.status_code == 503
        assert ready.json()["status"] == "degraded"
