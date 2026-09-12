"""P2-02: structured logs carry validated environment, correlation and safe redaction.

Unexpected failures are logged with a stack trace plus request/correlation
context, while the client only receives the generic 500 envelope.  Bearer
tokens, access keys and secret keys never appear in emitted JSON.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.logging import StructuredLogger, redact
from audio_platform_ops_api.settings import Settings
from audio_platform_worker.logging import WorkerLogger
from fastapi.testclient import TestClient
from pydantic import SecretStr

TOKEN = "t" * 32
SECRET_VALUE = "super-secret-access-key-9876"


def test_api_logger_environment_comes_from_settings_not_a_constant() -> None:
    development_logger = StructuredLogger("api-dev", environment="development")
    captured: list[dict[str, Any]] = []

    class _Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            captured.append(json.loads(record.getMessage()))

    handlers: list[logging.Handler] = []
    for name in ("api-dev", "api-internal"):
        logger = logging.getLogger(name)
        handler = _Capture()
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        handlers.append((logger, handler))
    try:
        development_logger.emit("test.event", details={"probe": 1})
        internal_logger = StructuredLogger("api-internal", environment="internal")
        internal_logger.emit("test.event", details={"probe": 2})
    finally:
        for logger, handler in handlers:
            logger.removeHandler(handler)
    assert len(captured) == 2
    assert captured[0]["environment"] == "development"
    assert captured[1]["environment"] == "internal"


def test_worker_logger_environment_comes_from_settings_not_a_constant() -> None:
    assert WorkerLogger("w1", environment="internal").emit.__self__._environment == "internal"
    assert WorkerLogger("w2", environment="development").emit.__self__._environment == "development"


def test_redaction_removes_credentials_from_any_payload() -> None:
    payload = {
        "operator_id": "operator_local",
        "authorization": f"Bearer {TOKEN}",
        "headers": {"X-Upload-Token": "capability-123", "X-Correlation-ID": "corr-1"},
        "password": "hunter2",
        "s3_secret_access_key": SECRET_VALUE,
        "details": {"access_key": "AKIA123", "safe": 42},
    }
    sanitized = redact(payload)
    joined = json.dumps(sanitized)
    assert TOKEN not in joined
    assert SECRET_VALUE not in joined
    assert "hunter2" not in joined
    assert "capability-123" not in joined
    assert "AKIA123" not in joined
    assert "operator_local" in joined
    assert "corr-1" in joined
    assert sanitized["details"]["safe"] == 42


def test_emitted_logs_never_contain_credentials(caplog: Any) -> None:
    import logging as log

    logger = StructuredLogger("api-redact-test", environment="internal")
    with caplog.at_level(log.DEBUG, logger="api-redact-test"):
        logger.emit(
            "job.publish",
            details={"provider": "s3", "s3_secret_access_key": SECRET_VALUE},
            authorization=f"Bearer {TOKEN}",
            operator_id="operator_local",
        )
    joined = caplog.text
    assert SECRET_VALUE not in joined
    assert TOKEN not in joined
    assert '"operator_id":"operator_local"' in joined.replace(" ", "")


def test_unhandled_500_logs_stack_and_correlation_but_keeps_envelope(tmp_path, caplog: Any) -> None:
    settings = Settings(
        database_url="sqlite://",
        dev_token=SecretStr(TOKEN),
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    # The ASGI test client re-raises unhandled exceptions by default; real
    # servers let the exception handler produce the response, so disable that
    # test-client behavior to exercise the production path.
    client = TestClient(build_app(container.settings, container), raise_server_exceptions=False)

    def boom(_service: Any, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom-for-logging-test")

    monkey = pytest.MonkeyPatch()
    monkey.setattr(container.service, "create_song", boom)
    try:
        with caplog.at_level(logging.ERROR, logger="audio-platform-ops-api"):
            with client:
                response = client.post(
                    "/api/songs",
                    json={"title": "unexpected"},
                    headers={"Authorization": f"Bearer {TOKEN}", "Idempotency-Key": "obs-1"},
                )
    finally:
        monkey.undo()

    # The client only ever gets the generic envelope, never the trace.
    assert response.status_code == 500, response.text
    body = response.json()["error"]
    assert body["code"] == "internal_error"
    assert "boom-for-logging-test" not in response.text

    # The server log has the trace and correlation context.
    request_id = body["request_id"]
    record = None
    for line in caplog.text.splitlines():
        if '"event":"http.error.unhandled"' not in line.replace(" ", ""):
            continue
        # caplog lines carry a logging prefix before the JSON payload.
        start = line.find("{")
        if start < 0:
            continue
        record = json.loads(line[start:])
        break
    assert record is not None
    assert record["environment"] == "development"
    assert record["level"] == "ERROR"
    assert record["request_id"] == request_id
    assert record["correlation_id"] == request_id
    assert record["operator_id"] == "operator_local"
    details = record["details"]
    assert details["error_type"] == "RuntimeError"
    assert any("boom-for-logging-test" in line for line in details["stack"])
    assert details["method"] == "POST"
    assert details["path"] == "/api/songs"


def test_expected_4xx_is_not_logged_as_server_error(tmp_path, caplog: Any) -> None:
    settings = Settings(
        database_url="sqlite://",
        dev_token=SecretStr(TOKEN),
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    client = TestClient(build_app(container.settings, container))
    with caplog.at_level(logging.INFO, logger="audio-platform-ops-api"):
        with client:
            response = client.post(
                "/api/songs",
                json={},
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
    assert 400 <= response.status_code < 500
    assert "http.error.unhandled" not in caplog.text
    assert '"level":"ERROR"' not in caplog.text
