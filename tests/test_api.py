from __future__ import annotations

import io
import json
import time
from collections.abc import Mapping
from typing import Any

from adapters import HmacJwtAuthenticator, InMemoryQuotaLedger
from audio_platform_api import ApiApplication

SECRET = b"local-api-test-secret-that-is-long-enough"


def _token(*, user_id: str = "user-a", tenant_id: str = "tenant-a") -> str:
    return HmacJwtAuthenticator.encode_for_testing(
        SECRET,
        user_id=user_id,
        tenant_id=tenant_id,
        expires_at=int(time.time()) + 300,
        roles=("member",),
    )


def _app() -> ApiApplication:
    quotas = InMemoryQuotaLedger()
    quotas.configure("tenant-a", "audio_minutes", 3)
    quotas.configure("tenant-b", "audio_minutes", 3)
    return ApiApplication(HmacJwtAuthenticator(SECRET), quotas)


def _request(
    app: ApiApplication,
    method: str,
    path: str,
    *,
    token: str | None = None,
    body: Mapping[str, Any] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ: dict[str, Any] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
    }
    if token is not None:
        environ["HTTP_AUTHORIZATION"] = f"Bearer {token}"
    captured: dict[str, Any] = {}

    def start_response(
        status: str,
        headers: list[tuple[str, str]],
        _exc_info: object | None = None,
    ) -> None:
        captured["status"] = status
        captured["headers"] = dict(headers)

    result = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split()[0]), captured["headers"], result


def _json_body(raw: bytes) -> dict[str, Any]:
    value = json.loads(raw)
    assert isinstance(value, dict)
    return value


def test_health_and_readiness_page_are_public() -> None:
    app = _app()

    status, headers, body = _request(app, "GET", "/healthz")
    assert status == 200
    assert headers["Content-Type"].startswith("application/json")
    assert _json_body(body)["account_policy"] == "external"

    status, headers, body = _request(app, "GET", "/")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert b"does not create accounts" in body


def test_identity_and_quota_lifecycle_is_tenant_scoped() -> None:
    app = _app()
    token_a = _token()

    status, _, body = _request(app, "GET", "/v1/me", token=token_a)
    assert status == 200
    assert _json_body(body) == {
        "roles": ["member"],
        "tenant_id": "tenant-a",
        "user_id": "user-a",
    }

    status, _, body = _request(
        app,
        "POST",
        "/v1/quotas/audio_minutes/reservations",
        token=token_a,
        body={"operation_id": "op-1", "amount": 2},
    )
    assert status == 201
    reservation = _json_body(body)
    assert reservation["state"] == "reserved"
    reservation_id = reservation["id"]

    status, _, body = _request(app, "GET", "/v1/quotas/audio_minutes", token=token_a)
    assert status == 200
    assert _json_body(body)["reserved"] == 2
    assert _json_body(body)["available"] == 1

    status, _, body = _request(
        app,
        "POST",
        f"/v1/quotas/reservations/{reservation_id}/commit",
        token=_token(user_id="user-b", tenant_id="tenant-b"),
    )
    assert status == 403

    status, _, body = _request(
        app,
        "POST",
        f"/v1/quotas/reservations/{reservation_id}/commit",
        token=token_a,
    )
    assert status == 200
    assert _json_body(body)["state"] == "committed"

    status, _, body = _request(app, "GET", "/v1/quotas/audio_minutes", token=token_a)
    assert status == 200
    assert _json_body(body)["used"] == 2


def test_quota_reservation_is_idempotent_and_enforces_limit() -> None:
    app = _app()
    token = _token()
    request = {"operation_id": "op-idempotent", "amount": 2}

    first_status, _, first_body = _request(
        app,
        "POST",
        "/v1/quotas/audio_minutes/reservations",
        token=token,
        body=request,
    )
    second_status, _, second_body = _request(
        app,
        "POST",
        "/v1/quotas/audio_minutes/reservations",
        token=token,
        body=request,
    )
    assert first_status == second_status == 201
    assert _json_body(first_body) == _json_body(second_body)

    status, _, body = _request(
        app,
        "POST",
        "/v1/quotas/audio_minutes/reservations",
        token=token,
        body={"operation_id": "op-too-large", "amount": 2},
    )
    assert status == 409
    assert _json_body(body)["error"] == "quota_exceeded"


def test_api_rejects_missing_identity_and_invalid_requests() -> None:
    app = _app()

    status, _, body = _request(app, "GET", "/v1/me")
    assert status == 401
    assert _json_body(body)["error"] == "unauthorized"

    status, _, body = _request(
        app,
        "POST",
        "/v1/quotas/audio_minutes/reservations",
        token=_token(),
        body={"operation_id": "bad", "amount": 0},
    )
    assert status == 400
    assert _json_body(body)["error"] == "invalid_request"

    status, _, body = _request(app, "GET", "/v1/quotas/unknown", token=_token())
    assert status == 404
    assert _json_body(body)["error"] == "quota_not_configured"
