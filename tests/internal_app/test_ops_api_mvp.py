from __future__ import annotations

import time

import pytest
from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings
from burmese_music.application import ApplicationConflict, InvalidRequest
from fastapi.testclient import TestClient

TOKEN = "t" * 32


def _client(tmp_path):
    settings = Settings(
        database_url="sqlite://",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    return TestClient(build_app(container.settings, container)), container


def test_status_is_public_but_library_requires_a_verified_operator(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        assert client.get("/api/status").json()["status"] == "ok"
        assert client.get("/api/songs").status_code == 401
        response = client.get("/api/songs", headers={"Authorization": f"Bearer {TOKEN}"})
        assert response.status_code == 200
        assert response.json() == {"items": [], "next_cursor": None}


def test_bearer_auth_scheme_is_case_insensitive(tmp_path):
    client, _ = _client(tmp_path)
    with client:
        for scheme in ("bearer", "BEARER"):
            response = client.get(
                "/api/songs",
                headers={"Authorization": f"{scheme} {TOKEN}"},
            )
            assert response.status_code == 200


def test_song_version_analysis_and_job_are_a_functional_thin_slice(tmp_path):
    client, _ = _client(tmp_path)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with client:
        created = client.post(
            "/api/songs",
            json={"title": "Local test song"},
            headers={**headers, "Idempotency-Key": "song-local-1"},
        )
        assert created.status_code == 201, created.text
        song = created.json()
        assert song["status"] == "draft"
        replayed = client.post(
            "/api/songs",
            json={"title": "Local test song"},
            headers={**headers, "Idempotency-Key": "song-local-1"},
        )
        assert replayed.status_code == 201
        assert replayed.json()["id"] == song["id"]
        conflict = client.post(
            "/api/songs",
            json={"title": "Different title"},
            headers={**headers, "Idempotency-Key": "song-local-1"},
        )
        assert conflict.status_code == 409

        payload = b"not-a-real-mp3-but-integrity-is-real"
        import hashlib

        session = client.post(
            "/api/assets/upload-sessions",
            json={
                "song_id": song["id"],
                "filename": "fixture.mp3",
                "media_type": "audio/mpeg",
                "size_bytes": len(payload),
                "content_hash": hashlib.sha256(payload).hexdigest(),
                "multipart": False,
            },
            headers={**headers, "Idempotency-Key": "upload-local-1"},
        )
        assert session.status_code == 201, session.text
        request = session.json()["requests"][0]
        uploaded = client.put(
            request["url"],
            content=payload,
            headers={
                **headers,
                "Idempotency-Key": "upload-bytes-local-1",
                "X-Upload-Token": request["headers"]["X-Upload-Token"],
            },
        )
        assert uploaded.status_code == 201, uploaded.text
        imported = client.post(
            "/api/assets/imports",
            json={"upload_id": session.json()["upload_id"], "completed_parts": []},
            headers={**headers, "Idempotency-Key": "import-local-1"},
        )
        assert imported.status_code == 201, imported.text
        asset_id = imported.json()["asset"]["id"]
        ranged = client.get(
            f"/api/assets/{asset_id}/download",
            headers={**headers, "Range": "bytes=0-3"},
        )
        assert ranged.status_code == 206
        assert ranged.content == payload[:4]
        assert ranged.headers["content-range"] == f"bytes 0-3/{len(payload)}"
        version = imported.json()["version"]
        assert version["state"] == "draft"

        analysis = client.post(
            "/api/analysis",
            json={
                "song_id": song["id"],
                "input_version_id": version["id"],
                "analyzer_kind": "media.metadata",
            },
            headers={**headers, "Idempotency-Key": "analysis-local-1"},
        )
        assert analysis.status_code == 202, analysis.text
        job_id = analysis.json()["job_id"]
        for _ in range(20):
            job = client.get(f"/api/jobs/{job_id}", headers=headers).json()
            if job["state"] in {"succeeded", "failed"}:
                break
            time.sleep(0.02)
        assert job["state"] == "succeeded", job
        inspected = client.get(f"/api/assets/{asset_id}/analysis", headers=headers)
        assert inspected.status_code == 200, inspected.text
        assert inspected.json()["items"][0]["result"]["asset_id"] == asset_id
        graph = client.get(f"/api/songs/{song['id']}/versions", headers=headers)
        assert graph.status_code == 200
        assert graph.json()["active_version_id"] == version["id"]
        activities = client.get(f"/api/activities?song_id={song['id']}", headers=headers)
        assert activities.status_code == 200
        activity_items = activities.json()["items"]
        assert {item["kind"] for item in activity_items} == {
            "version.created",
            "analysis.completed",
        }
        analysis_activity = next(
            item for item in activity_items if item["kind"] == "analysis.completed"
        )
        assert analysis_activity["details"]["job_id"] == job_id


def test_upload_capability_also_requires_the_bound_operator(tmp_path):
    client, container = _client(tmp_path)
    service = container.service
    song = service.create_song("Bound upload", "operator_local")
    with pytest.raises(InvalidRequest, match="supported range"):
        service.create_upload_session(
            song_id=song["id"],
            filename="too-large.wav",
            media_type="audio/wav",
            size_bytes=2 * 1024 * 1024 * 1024 + 1,
            content_hash="0" * 64,
            multipart=False,
            operator_id="operator_local",
            correlation_id="bound-upload-too-large",
        )
    payload = b"bound-upload"
    import hashlib

    session = service.create_upload_session(
        song_id=song["id"],
        filename="bound.wav",
        media_type="audio/wav",
        size_bytes=len(payload),
        content_hash=hashlib.sha256(payload).hexdigest(),
        multipart=False,
        operator_id="operator_local",
        correlation_id="bound-upload-correlation",
    )
    upload_id = session["upload_id"]
    token = session["requests"][0]["headers"]["X-Upload-Token"]

    with pytest.raises(ApplicationConflict, match="another operator"):
        service.write_upload(upload_id, payload, token, operator_id="operator_other")
    with pytest.raises(ApplicationConflict, match="another operator"):
        service.write_upload(upload_id, payload, token)

    completed = service.write_upload(upload_id, payload, token, operator_id="operator_local")
    assert completed["state"] == "completed"


def test_human_capabilities_fail_closed_and_invalid_requests_are_safe(tmp_path):
    client, _ = _client(tmp_path)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with client:
        response = client.post(
            "/api/eval/runs",
            json={
                "spec_id": "phase1",
                "spec_hash": "0" * 64,
                "candidate": "local",
                "dataset_hash": "1" * 64,
            },
            headers={**headers, "Idempotency-Key": "eval-1"},
        )
        assert response.status_code == 201
        run_id = response.json()["id"]
        blocked = client.post(
            f"/api/eval/runs/{run_id}/ratings",
            json={"item_id": "x", "metric_id": "naturalness", "value": 4},
            headers={**headers, "Idempotency-Key": "rating-1"},
        )
        assert blocked.status_code == 422
        invalid = client.post("/api/songs", json={}, headers=headers)
        assert invalid.status_code == 400
        assert invalid.json()["error"]["code"] == "invalid_request"


def test_generation_route_is_registered_but_remains_fail_closed_without_gates(tmp_path):
    client, _ = _client(tmp_path)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with client:
        response = client.post(
            "/api/generation",
            json={
                "song_id": "song_missing",
                "use_case": "internal.music_generation",
                "provider_id": "minimax",
                "model_id": "minimax-music-3.0",
                "evidence_key": "probe/request",
                "parameters": {"prompt": "instrumental Burmese pop"},
            },
            headers={**headers, "Idempotency-Key": "generation-gate-test"},
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "capability_unavailable"


def test_qc_and_performer_surfaces_are_registered_and_remain_explicitly_gated(tmp_path):
    client, _ = _client(tmp_path)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with client:
        qc = client.post(
            "/api/qc",
            json={"version_id": "version_missing", "checks": {"clipping": "pass"}},
            headers={**headers, "Idempotency-Key": "qc-gate-test"},
        )
        assert qc.status_code == 422
        assert qc.json()["error"]["code"] == "capability_unavailable"
        tasks = client.get("/api/performers/tasks", headers=headers)
        assert tasks.status_code == 200
        assert tasks.json() == {"items": [], "next_cursor": None}


def test_performance_order_routes_are_available_for_explicit_human_assignments(tmp_path):
    client, container = _client(tmp_path)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    song = container.service.create_song("Order API fixture", "operator_local")
    asset = container.repository.create_asset(
        asset_id="asset-order-api-fixture",
        kind="audio.source",
        object_uri="file:///order-api-fixture.wav",
        content_hash="0" * 64,
        size_bytes=1,
        media_type="audio/wav",
        operator_id="operator_local",
    )
    version = container.repository.create_version(
        song_id=song["id"],
        asset_id=asset["id"],
        role="audio.source",
        operator_id="operator_local",
    )
    with client:
        created = client.post(
            "/api/performance-orders",
            json={
                "version_id": version["id"],
                "assignments": [{"source": "human", "role": "lead"}],
            },
            headers={**headers, "Idempotency-Key": "order-api-1"},
        )
        assert created.status_code == 201, created.text
        order = created.json()
        assert order["state"] == "not_requested"
        listed = client.get("/api/performance-orders", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["items"][0]["id"] == order["id"]
        transitioned = client.post(
            f"/api/performance-orders/{order['id']}/transition",
            json={"next_state": "preparing", "expected_revision": 0},
            headers={**headers, "Idempotency-Key": "order-transition-1"},
        )
        assert transitioned.status_code == 200, transitioned.text
        assert transitioned.json()["revision"] == 1


def test_standalone_health_reports_database_storage_and_worker(tmp_path):
    settings = Settings(
        database_url="sqlite://",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    container.startup()
    try:
        health = container.health()
        assert health["status"] == "ready"
        assert set(health["dependencies"]) == {"database", "object_storage", "worker"}
        assert health["dependencies"]["database"] == "ready"
        assert health["dependencies"]["worker"] == "ready"
    finally:
        container.shutdown()
