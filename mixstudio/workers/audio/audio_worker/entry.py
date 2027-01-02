"""JSON stdin/stdout protocol entrypoint for the MixStudio audio worker."""

from __future__ import annotations

import json
import sys

from audio_kernel.capabilities import (
    AudioNonFiniteError,
    AudioTruncationError,
    CapabilityNotRegistered,
    CapabilityUnavailable,
)

from .capabilities import build_registry
from .errors import WorkerError
from .protocol import SCHEMA, PathGuard, parse_request


def _error_response(code: str, message: str) -> dict[str, object]:
    return {
        "schema": SCHEMA,
        "ok": False,
        "error": {"code": code, "message": message[:500]},
    }


def handle(raw: str) -> tuple[int, dict[str, object]]:
    """Process one JSON request and return an exit code plus response object."""
    try:
        request = parse_request(raw)
        guard = PathGuard(request.root)
        registry = build_registry(guard, request.tools, request.timeout_seconds)
        try:
            result = registry.execute(
                request.capability_id,
                source_uri=request.source,
                parameters=request.parameters,
            )
        except WorkerError:
            raise
        except CapabilityNotRegistered as exc:
            raise WorkerError(
                "UNKNOWN_CAPABILITY", f"unknown capability: {request.capability_id}"
            ) from exc
        except CapabilityUnavailable as exc:
            raise WorkerError("CAPABILITY_UNAVAILABLE", str(exc)) from exc
        except AudioTruncationError as exc:
            raise WorkerError("TRUNCATED", str(exc), exit_code=3) from exc
        except AudioNonFiniteError as exc:
            raise WorkerError("NON_FINITE", str(exc), exit_code=3) from exc
        except ValueError as exc:
            raise WorkerError("INVALID_REQUEST", str(exc)) from exc
        artifact_uris = list(result.artifact_uris)
        if not all(isinstance(uri, str) for uri in artifact_uris):
            raise WorkerError("WORKER_FAILED", "artifact paths must be strings", exit_code=3)
        response: dict[str, object] = {
            "schema": SCHEMA,
            "ok": True,
            "capabilityId": request.capability_id,
            "result": {
                "payload": dict(result.payload),
                "artifactUris": artifact_uris,
                "measurements": dict(result.measurements),
            },
        }
        return 0, response
    except WorkerError as exc:
        return exc.exit_code, _error_response(exc.code, exc.message)
    except Exception as exc:  # noqa: BLE001 - protocol must fail closed on unexpected errors
        return 3, _error_response("WORKER_FAILED", f"{type(exc).__name__}: {exc}")


def main() -> int:
    try:
        raw = sys.stdin.read()
    except (OSError, UnicodeDecodeError) as exc:
        code, response = 2, _error_response("INVALID_REQUEST", f"cannot read request: {exc}")
    else:
        code, response = handle(raw)
    try:
        encoded = json.dumps(response, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        code = 3
        encoded = json.dumps(
            _error_response("WORKER_FAILED", f"response is not serializable: {exc}"),
            allow_nan=False,
            separators=(",", ":"),
        )
    sys.stdout.write(encoded + "\n")
    sys.stdout.flush()
    return code
