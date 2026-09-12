"""Shared route helpers; no domain or persistence decisions live here."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from adapters.storage import CapabilityUnavailable as StorageCapabilityUnavailable
from adapters.storage import (
    CleanupApprovalRequired,
    CleanupSetChanged,
    ObjectNotFound,
    ObjectStoreError,
)
from burmese_music.application import (
    ApplicationConflict,
    CapabilityUnavailable,
    Forbidden,
    InvalidRequest,
    NotFound,
)
from fastapi import HTTPException, Request


def service(request: Request) -> Any:
    return request.app.state.container.service


def public_asset(asset: Mapping[str, Any]) -> dict[str, Any]:
    """Remove host-local paths before an asset crosses the HTTP boundary."""

    if not isinstance(asset, Mapping):
        return {}
    return {key: value for key, value in asset.items() if key != "source_path"}


def public_version(version: Mapping[str, Any]) -> dict[str, Any]:
    value = dict(version)
    value["asset_links"] = [
        {"role": link.get("role"), "asset": public_asset(link.get("asset", {}))}
        for link in version.get("asset_links", [])
        if isinstance(link, Mapping)
    ]
    return value


def require_idempotency(request: Request) -> str:
    """Require the stable replay key used by every mutating HTTP operation."""

    key = request.headers.get("Idempotency-Key", "").strip()
    if not key or len(key) > 300:
        raise HTTPException(
            status_code=400,
            detail={
                "code": "invalid_request",
                "message": "Idempotency-Key is required and must be at most 300 characters",
            },
        )
    return key


def page_args(limit: int, cursor: str | None) -> tuple[int, str | None]:
    if not 1 <= limit <= 100:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_request", "message": "limit must be 1 through 100"},
        )
    if cursor is not None and (not cursor or len(cursor) > 300):
        raise HTTPException(
            status_code=400, detail={"code": "invalid_request", "message": "cursor is invalid"}
        )
    return limit, cursor


def translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, InvalidRequest):
        return HTTPException(
            status_code=400,
            detail={"code": "invalid_request", "message": str(exc)},
        )
    if isinstance(exc, Forbidden):
        return HTTPException(
            status_code=403,
            detail={"code": "forbidden", "message": str(exc)},
        )
    if isinstance(exc, PermissionError):
        return HTTPException(
            status_code=403,
            detail={"code": "capability_unavailable", "message": str(exc)},
        )
    if isinstance(exc, ObjectNotFound):
        return HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "object was not found"},
        )
    if isinstance(exc, StorageCapabilityUnavailable):
        return HTTPException(
            status_code=422,
            detail={
                "code": "capability_unavailable",
                "message": "storage capability is unavailable",
            },
        )
    if isinstance(exc, CleanupApprovalRequired):
        return HTTPException(
            status_code=403,
            detail={"code": "cleanup_approval_required", "message": str(exc)},
        )
    if isinstance(exc, CleanupSetChanged):
        return HTTPException(
            status_code=409,
            detail={"code": "cleanup_set_changed", "message": str(exc)},
        )
    if isinstance(exc, ObjectStoreError):
        return HTTPException(
            status_code=409,
            detail={
                "code": "content_conflict",
                "message": "object storage operation conflicted",
            },
        )
    if isinstance(exc, NotFound):
        return HTTPException(status_code=404, detail={"code": "not_found", "message": str(exc)})
    if isinstance(exc, CapabilityUnavailable):
        return HTTPException(status_code=422, detail={"code": exc.code, "message": str(exc)})
    if isinstance(exc, ApplicationConflict):
        mapping = {
            "invalid_title": 400,
            "invalid_request": 400,
            "forbidden": 403,
            "content_conflict": 409,
            "revision_conflict": 409,
            "state_conflict": 409,
            "idempotency_conflict": 409,
            "version_song_mismatch": 409,
            "run_closed": 409,
            "metric_not_declared": 400,
            "duplicate_rating": 409,
            "coverage_incomplete": 409,
            "raters_incomplete": 409,
            "invalid_rating_domain": 400,
        }
        return HTTPException(
            status_code=mapping.get(exc.code, 409), detail={"code": exc.code, "message": str(exc)}
        )
    message = str(exc)
    if message in {"revision_conflict", "state_conflict", "idempotency_conflict"}:
        return HTTPException(
            status_code=409,
            detail={"code": message, "message": "request conflicts with current state"},
        )
    if isinstance(exc, ValueError):
        return HTTPException(
            status_code=400, detail={"code": "invalid_request", "message": str(exc)}
        )
    # Unknown exceptions must reach the global unhandled exception handler so
    # the real trace is written to the structured server log; the client still
    # receives the generic 500 envelope from that handler, never internal
    # details.  Routing them through HTTPException here would swallow traces.
    raise exc
