"""P2-01: explicit application error taxonomy maps deterministically to HTTP.

Known application errors carry stable codes and always map to deterministic
4xx responses; anything not deriving from ApplicationError stays an unexpected
internal 500 with a correlation id.  The taxonomy module is transport-neutral:
it must never import FastAPI/HTTP machinery.
"""

from __future__ import annotations

from typing import Any, cast

import pytest
from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.routes.common import translate_error
from audio_platform_ops_api.settings import Settings
from burmese_music.application import (
    ApplicationConflict,
    ApplicationError,
    CapabilityUnavailable,
    Forbidden,
    HumanGateRequired,
    InvalidRequest,
    NotFound,
)
from fastapi import HTTPException
from pydantic import SecretStr

TOKEN = "t" * 32


def test_taxonomy_is_stable_and_explicit() -> None:
    assert issubclass(ApplicationError, RuntimeError)
    assert issubclass(InvalidRequest, ApplicationError)
    assert issubclass(NotFound, ApplicationError)
    assert issubclass(Forbidden, ApplicationError)
    assert issubclass(ApplicationConflict, ApplicationError)
    assert issubclass(CapabilityUnavailable, ApplicationError)
    assert issubclass(HumanGateRequired, ApplicationError)
    assert ApplicationConflict("m", code="state_conflict").code == "state_conflict"
    assert CapabilityUnavailable("m").code == "capability_unavailable"
    assert HumanGateRequired().code == "human_gate_required"


def test_known_errors_map_to_their_4xx_codes() -> None:
    cases = (
        (InvalidRequest("bad"), 400, "invalid_request"),
        (NotFound("gone"), 404, "not_found"),
        (Forbidden("no"), 403, "forbidden"),
        (ApplicationConflict("conflict", code="state_conflict"), 409, "state_conflict"),
        (ApplicationConflict("conflict", code="revision_conflict"), 409, "revision_conflict"),
        (ApplicationConflict("conflict", code="content_conflict"), 409, "content_conflict"),
        (ApplicationConflict("conflict", code="idempotency_conflict"), 409, "idempotency_conflict"),
        (CapabilityUnavailable("nope"), 422, "capability_unavailable"),
        (HumanGateRequired(), 422, "human_gate_required"),
    )
    for exc, status, code in cases:
        converted = translate_error(exc)
        assert isinstance(converted, HTTPException)
        assert converted.status_code == status
        detail = cast(dict[str, Any], converted.detail)
        assert detail["code"] == code


def test_unknown_errors_are_unexpected_internal_500s() -> None:
    message = "some random failure"
    with pytest.raises(RuntimeError, match=message):
        translate_error(RuntimeError(message))
    # Legacy validation ValueError keeps the compatibility 400 mapping.
    converted_value = translate_error(ValueError("legacy validation"))
    assert converted_value.status_code == 400
    value_detail = cast(dict[str, Any], converted_value.detail)
    assert value_detail["code"] == "invalid_request"


def _client(tmp_path):
    settings = Settings(
        database_url="sqlite://",
        dev_token=SecretStr(TOKEN),
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    return build_app(container.settings, container), container


def test_http_invalid_upload_request_returns_400_invalid_request(tmp_path) -> None:
    app, container = _client(tmp_path)
    from fastapi.testclient import TestClient

    client = TestClient(app)
    service = container.service
    song = service.create_song("Error mapping", "operator_local")
    with client:
        created = client.post(
            "/api/assets/upload-sessions",
            json={
                "song_id": song["id"],
                "filename": "../bad.wav",
                "media_type": "audio/wav",
                "size_bytes": 1,
                "content_hash": "0" * 64,
                "multipart": False,
            },
            headers={
                "Authorization": f"Bearer {TOKEN}",
                "Idempotency-Key": "error-map-1",
            },
        )
        assert created.status_code == 400, created.text
        assert created.json()["error"]["code"] == "invalid_request"
        assert created.json()["error"]["request_id"]


def test_http_human_gated_multipart_returns_422_human_gate_required(tmp_path) -> None:
    settings = Settings(
        database_url="sqlite://",
        dev_token=SecretStr(TOKEN),
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
        human_gates_enabled=False,
    )
    container = build_test_container(settings)
    from fastapi.testclient import TestClient

    client = TestClient(build_app(container.settings, container))
    service = container.service
    song = service.create_song("Gated", "operator_local")
    with client:
        response = client.post(
            "/api/assets/upload-sessions",
            json={
                "song_id": song["id"],
                "filename": "big.bin",
                "media_type": "audio/wav",
                "size_bytes": 40 * 1024 * 1024,
                "content_hash": "a" * 64,
                "multipart": True,
            },
            headers={
                "Authorization": f"Bearer {TOKEN}",
                "Idempotency-Key": "error-map-2",
            },
        )
        assert response.status_code == 422, response.text
        body = response.json()["error"]
        assert body["code"] == "human_gate_required"
        assert body["request_id"]


def test_application_errors_do_not_leak_http_classes() -> None:
    from burmese_music.application import errors as errors_module

    assert not hasattr(errors_module, "fastapi")
    assert not hasattr(errors_module, "HTTPException")
