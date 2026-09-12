from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/internal-app/current-api.json"


def _load() -> dict[str, Any]:
    value = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def test_current_api_evidence_has_a_complete_route_inventory() -> None:
    data = _load()
    assert data["schema"] == "audio-platform.current-api/v1"
    datetime.fromisoformat(data["observed_at"])

    expected_routes = {
        ("GET", "/healthz"),
        ("GET", "/"),
        ("GET", "/v1/me"),
        ("GET", "/v1/quotas/{resource}"),
        ("POST", "/v1/quotas/{resource}/reservations"),
        ("ANY", "/v1/quotas/reservations/{reservation_id}"),
        ("POST", "/v1/quotas/reservations/{reservation_id}/commit"),
        ("POST", "/v1/quotas/reservations/{reservation_id}/release"),
    }
    routes = data["routes"]
    assert isinstance(routes, list)
    observed_routes = {(entry["method"], entry["path"]) for entry in routes}
    assert observed_routes == expected_routes
    for entry in routes:
        assert set(entry) == {
            "path",
            "method",
            "auth_input",
            "request_shape",
            "result_shape",
            "source_symbol",
            "covering_tests",
        }
        assert entry["source_symbol"] == "ApiApplication._dispatch"
        assert isinstance(entry["covering_tests"], list)
        assert entry["request_shape"]
        assert entry["result_shape"]
        if entry["path"] in {"/healthz", "/"}:
            assert entry["auth_input"] == "none"
        else:
            assert "Authorization" in entry["auth_input"]


def test_current_api_evidence_binds_to_existing_sources_without_secrets() -> None:
    data = _load()
    for source in data["sources"]:
        assert set(source) == {"path", "sha256"}
        assert not source["path"].startswith("/")
        assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
        assert (ROOT / source["path"]).is_file()

    source_text = (ROOT / "apps/api/src/audio_platform_api/app.py").read_text(encoding="utf-8")
    for route in ("/healthz", "/v1/me", "/v1/quotas", "reservations"):
        assert route in source_text
    assert hashlib.sha256(
        (ROOT / "apps/api/src/audio_platform_api/app.py").read_bytes()
    ).hexdigest() == next(
        source["sha256"]
        for source in data["sources"]
        if source["path"] == "apps/api/src/audio_platform_api/app.py"
    )

    assert isinstance(data["identity"], dict)
    assert "Bearer HS256 JWT" in data["identity"]["input"]
    assert "sub -> user_id" in data["identity"]["claims"]
    assert "tenant_id or tenant -> tenant_id" in data["identity"]["claims"]
    assert isinstance(data["tenant_quota"]["errors"], list)
    assert data["unknowns"]
    serialized = json.dumps(data, ensure_ascii=False)
    assert not re.search(r"(?i)\b(?:TBD|TODO)\b|<placeholder>", serialized)
