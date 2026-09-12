from __future__ import annotations

from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings
from fastapi.testclient import TestClient

TOKEN = "t" * 32


def test_storage_status_and_admin_maintenance_routes_are_audited(tmp_path):
    settings = Settings(
        database_url="sqlite://",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    client = TestClient(build_app(container.settings, container))
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with client:
        status = client.get("/api/system/storage", headers=headers)
        assert status.status_code == 200
        assert status.json()["backend"] == "filesystem"

        missing_scan_key = client.post("/api/system/storage/orphans/scan", headers=headers)
        assert missing_scan_key.status_code == 400
        assert missing_scan_key.json()["error"]["code"] == "invalid_request"

        inventory_response = client.post(
            "/api/system/storage/orphans/scan",
            headers={**headers, "Idempotency-Key": "storage-scan-1"},
        )
        assert inventory_response.status_code == 200, inventory_response.text
        inventory = inventory_response.json()
        assert inventory["candidates"] == []

        approval_response = client.post(
            "/api/system/storage/orphans/approve",
            json={"inventory": inventory},
            headers={**headers, "Idempotency-Key": "storage-approve-1"},
        )
        assert approval_response.status_code == 200, approval_response.text
        approval = approval_response.json()

        cleanup_response = client.post(
            "/api/system/storage/orphans/cleanup",
            json={"inventory": inventory, "approval": approval, "dry_run": True},
            headers={**headers, "Idempotency-Key": "storage-cleanup-1"},
        )
        assert cleanup_response.status_code == 200, cleanup_response.text
        assert cleanup_response.json()["deleted_count"] == 0

        sweep_response = client.post(
            "/api/system/storage/ingestion/sweep",
            headers={**headers, "Idempotency-Key": "storage-sweep-1"},
        )
        assert sweep_response.status_code == 200, sweep_response.text

        missing = client.post(
            "/api/system/storage/assets/missing/verify",
            headers={**headers, "Idempotency-Key": "storage-verify-1"},
        )
        assert missing.status_code == 404

    assert {event["action"] for event in container.repository.audit_events} >= {
        "storage.orphan_scan",
        "storage.orphan_approve",
        "storage.orphan_cleanup.dry_run",
        "storage.ingestion_sweep",
    }
