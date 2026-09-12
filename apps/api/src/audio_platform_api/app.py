"""Small dependency-free WSGI API for identity and quota contract tests."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from wsgiref.types import StartResponse, WSGIEnvironment

from adapters import (
    AuthenticationError,
    Authenticator,
    Identity,
    QuotaExceeded,
    QuotaLedger,
    QuotaNotConfigured,
    QuotaReservation,
    QuotaSnapshot,
    ReservationConflict,
    ReservationNotFound,
)


@dataclass(frozen=True, slots=True)
class ApiConfig:
    service_name: str = "audio-platform-api"
    max_body_bytes: int = 64 * 1024
    static_index: Path | None = None

    def __post_init__(self) -> None:
        if not self.service_name or self.service_name.strip() != self.service_name:
            raise ValueError("service_name must be a non-empty identifier")
        if self.max_body_bytes < 1:
            raise ValueError("max_body_bytes must be positive")


class ApiApplication:
    """WSGI application exposing only infrastructure-safe Phase-3 endpoints."""

    def __init__(
        self,
        authenticator: Authenticator,
        quotas: QuotaLedger,
        *,
        config: ApiConfig | None = None,
    ) -> None:
        self._authenticator = authenticator
        self._quotas = quotas
        self._config = config or ApiConfig()
        self._index = self._load_index(self._config.static_index)

    def __call__(self, environ: WSGIEnvironment, start_response: StartResponse) -> list[bytes]:
        try:
            status, content_type, payload = self._dispatch(environ)
        except AuthenticationError as exc:
            status, content_type, payload = self._error(
                HTTPStatus.UNAUTHORIZED,
                "unauthorized",
                str(exc),
            )
        except QuotaNotConfigured as exc:
            status, content_type, payload = self._error(
                HTTPStatus.NOT_FOUND,
                "quota_not_configured",
                str(exc),
            )
        except QuotaExceeded as exc:
            status, content_type, payload = self._error(
                HTTPStatus.CONFLICT,
                "quota_exceeded",
                str(exc),
            )
        except ReservationNotFound as exc:
            status, content_type, payload = self._error(
                HTTPStatus.NOT_FOUND,
                "reservation_not_found",
                str(exc),
            )
        except ReservationConflict as exc:
            status, content_type, payload = self._error(
                HTTPStatus.CONFLICT,
                "reservation_conflict",
                str(exc),
            )
        except PermissionError as exc:
            status, content_type, payload = self._error(
                HTTPStatus.FORBIDDEN,
                "forbidden",
                str(exc),
            )
        except ValueError as exc:
            status, content_type, payload = self._error(
                HTTPStatus.BAD_REQUEST,
                "invalid_request",
                str(exc),
            )
        except Exception:
            status, content_type, payload = self._error(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "internal_error",
                "the server could not complete the request",
            )

        body = payload.encode("utf-8")
        start_response(
            f"{status.value} {status.phrase}",
            [
                ("Content-Type", content_type),
                ("Content-Length", str(len(body))),
                ("Cache-Control", "no-store"),
            ],
        )
        return [body]

    def _dispatch(self, environ: WSGIEnvironment) -> tuple[HTTPStatus, str, str]:
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        path = unquote(str(environ.get("PATH_INFO", "/")))
        if method == "GET" and path == "/healthz":
            return self._json(
                HTTPStatus.OK,
                {
                    "status": "ok",
                    "service": self._config.service_name,
                    "phase2_foundation": True,
                    "account_policy": "external",
                },
            )
        if method == "GET" and path == "/":
            return HTTPStatus.OK, "text/html; charset=utf-8", self._index

        identity = self._authenticate(environ)
        if method == "GET" and path == "/v1/me":
            return self._json(
                HTTPStatus.OK,
                {
                    "user_id": identity.user_id,
                    "tenant_id": identity.tenant_id,
                    "roles": list(identity.roles),
                },
            )

        parts = [part for part in path.split("/") if part]
        if len(parts) == 3 and parts[:2] == ["v1", "quotas"] and method == "GET":
            snapshot = self._quotas.snapshot(identity.tenant_id, parts[2])
            return self._json(HTTPStatus.OK, self._snapshot_payload(snapshot))
        if len(parts) == 4 and parts[:3] == ["v1", "quotas", "reservations"]:
            # This shape is reserved for future resource-specific routes.
            raise ValueError("use /v1/quotas/{resource}/reservations for a reservation")
        if (
            len(parts) == 4
            and parts[0:2] == ["v1", "quotas"]
            and parts[3] == "reservations"
            and method == "POST"
        ):
            body = self._read_json(environ)
            operation_id = self._string(body.get("operation_id"), "operation_id")
            amount = self._positive_int(body.get("amount"), "amount")
            reservation = self._quotas.reserve(identity.tenant_id, parts[2], operation_id, amount)
            return self._json(HTTPStatus.CREATED, self._reservation_payload(reservation))

        if (
            len(parts) == 5
            and parts[:3] == ["v1", "quotas", "reservations"]
            and parts[4] in {"commit", "release"}
            and method == "POST"
        ):
            reservation = self._quotas.get_reservation(parts[3])
            self._require_tenant(identity, reservation)
            updated = (
                self._quotas.commit(parts[3])
                if parts[4] == "commit"
                else self._quotas.release(parts[3])
            )
            return self._json(HTTPStatus.OK, self._reservation_payload(updated))

        return self._error(HTTPStatus.NOT_FOUND, "not_found", "route does not exist")

    def _authenticate(self, environ: WSGIEnvironment) -> Identity:
        authorization = environ.get("HTTP_AUTHORIZATION")
        return self._authenticator.authenticate(
            authorization if isinstance(authorization, str) else None
        )

    def _read_json(self, environ: WSGIEnvironment) -> Mapping[str, Any]:
        raw_length = environ.get("CONTENT_LENGTH", "")
        try:
            length = int(raw_length) if raw_length else 0
        except (TypeError, ValueError) as exc:
            raise ValueError("Content-Length must be an integer") from exc
        if length < 0 or length > self._config.max_body_bytes:
            raise ValueError("request body is too large")
        stream = environ.get("wsgi.input")
        if stream is None or not hasattr(stream, "read"):
            raise ValueError("request body is missing")
        raw = stream.read(self._config.max_body_bytes + 1)
        if not isinstance(raw, bytes) or len(raw) > self._config.max_body_bytes:
            raise ValueError("request body is too large")
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("request body must be valid JSON") from exc
        if not isinstance(value, Mapping):
            raise ValueError("request body must be a JSON object")
        return value

    @staticmethod
    def _string(value: object, name: str) -> str:
        if not isinstance(value, str) or not value or value.strip() != value:
            raise ValueError(f"{name} must be a non-empty string")
        return value

    @staticmethod
    def _positive_int(value: object, name: str) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
        return value

    @staticmethod
    def _require_tenant(identity: Identity, reservation: QuotaReservation) -> None:
        if reservation.tenant_id != identity.tenant_id:
            raise PermissionError("reservation belongs to another tenant")

    @staticmethod
    def _snapshot_payload(snapshot: QuotaSnapshot) -> dict[str, Any]:
        return {
            "tenant_id": snapshot.tenant_id,
            "resource": snapshot.resource,
            "limit": snapshot.limit,
            "used": snapshot.used,
            "reserved": snapshot.reserved,
            "available": snapshot.available,
        }

    @staticmethod
    def _reservation_payload(reservation: QuotaReservation) -> dict[str, Any]:
        return {
            "id": reservation.id,
            "operation_id": reservation.operation_id,
            "tenant_id": reservation.tenant_id,
            "resource": reservation.resource,
            "amount": reservation.amount,
            "state": reservation.state.value,
        }

    @staticmethod
    def _json(status: HTTPStatus, payload: Mapping[str, Any]) -> tuple[HTTPStatus, str, str]:
        return status, "application/json; charset=utf-8", json.dumps(payload, sort_keys=True)

    @staticmethod
    def _error(status: HTTPStatus, code: str, message: str) -> tuple[HTTPStatus, str, str]:
        return ApiApplication._json(status, {"error": code, "message": message})

    @staticmethod
    def _load_index(path: Path | None) -> str:
        if path is not None:
            return path.read_text(encoding="utf-8")
        default = Path(__file__).with_name("static") / "index.html"
        if default.is_file():
            return default.read_text(encoding="utf-8")
        return "<!doctype html><title>audio platform</title>"


def create_app(
    authenticator: Authenticator,
    quotas: QuotaLedger,
    *,
    config: ApiConfig | None = None,
) -> ApiApplication:
    return ApiApplication(authenticator, quotas, config=config)


def main() -> int:
    from adapters import HmacJwtAuthenticator, InMemoryQuotaLedger

    secret = os.environ.get("APX_JWT_SECRET")
    if not secret:
        raise SystemExit("APX_JWT_SECRET is required for the local API server")
    from wsgiref.simple_server import make_server

    app = create_app(HmacJwtAuthenticator(secret.encode("utf-8")), InMemoryQuotaLedger())
    port = int(os.environ.get("APX_API_PORT", "8080"))
    with make_server("127.0.0.1", port, app) as server:
        print(f"audio-platform-api listening on http://127.0.0.1:{port}")
        server.serve_forever()
    return 0
