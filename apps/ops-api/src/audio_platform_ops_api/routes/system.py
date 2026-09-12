from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from ..audit import correlation_id
from ..response_models import (
    AudioCapabilityList,
    CleanupApproval,
    CleanupResult,
    Health,
    Liveness,
    OrphanInventory,
    ProviderList,
    StorageStatus,
    SweepResult,
    SystemMetrics,
    VerifyResult,
)
from ..schemas import OrphanApprovalRequest, OrphanCleanupRequest
from ..security import OperatorIdentity, require_roles
from .common import require_idempotency, service, translate_error

router = APIRouter(prefix="/system", tags=["system"])


def _readiness(request: Request) -> dict[str, Any]:
    """Bounded dependency probes; never credentials or sensitive file contents."""

    return request.app.state.container.health()


def _health_response(payload: dict[str, Any]) -> Response:
    return Response(
        content=__import__("json").dumps(payload),
        media_type="application/json",
        status_code=200 if payload["status"] == "ready" else 503,
    )


@router.get("/live", responses={200: {"model": Liveness}})
def live() -> dict[str, str]:
    """Liveness: the process can answer.  No probes, no dependency I/O."""

    return {"status": "ok"}


@router.get(
    "/ready",
    responses={200: {"model": Health}, 503: {"model": Health}},
)
def ready(request: Request) -> Response:
    """Readiness: validated configuration and durable dependencies usable."""

    return _health_response(_readiness(request))


@router.get(
    "/health",
    responses={200: {"model": Health}, 503: {"model": Health}},
)
def health(
    request: Request,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> Response:
    payload = _readiness(request)
    operational = request.app.state.container.metrics()
    payload["revision"] = operational["revision"]
    payload["metrics"] = operational["jobs"]
    return _health_response(payload)


@router.get("/metrics", responses={200: {"model": SystemMetrics}})
def metrics(
    request: Request,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    """Safe operational counters: revisions and durable job state, no secrets."""

    return request.app.state.container.metrics()


@router.get("/audio-capabilities", responses={200: {"model": AudioCapabilityList}})
def audio_capabilities(
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, object]:
    """Report executable/optional audio capabilities without importing them eagerly."""

    from audio_providers import capability_report

    return {"items": list(capability_report())}


@router.get("/providers", responses={200: {"model": ProviderList}})
def providers(
    request: Request,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, object]:
    return {"items": list(service(request).providers())}


@router.get("/storage", responses={200: {"model": StorageStatus}})
def storage(
    request: Request,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, object]:
    return dict(service(request).storage_status())


@router.post("/storage/orphans/scan", responses={200: {"model": OrphanInventory}})
def scan_orphans(
    request: Request,
    identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    """Build a read-only orphan inventory from durable repository references."""

    # The scan itself is read-only with respect to object bytes, but it emits
    # an append-only audit event.  Treat it as a mutating HTTP operation so a
    # browser replay cannot create an unbounded series of indistinguishable
    # audit rows without an idempotency key.
    require_idempotency(request)
    try:
        result = dict(
            service(request).scan_orphans(
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/storage/orphans/approve", responses={200: {"model": CleanupApproval}})
def approve_orphans(
    request: Request,
    body: OrphanApprovalRequest,
    identity: OperatorIdentity = Depends(require_roles("admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        result = dict(
            service(request).approve_orphan_inventory(
                body.inventory.model_dump(mode="json", by_alias=True),
                approved_by=identity.operator_id,
                actor_role=identity.role,
                correlation_id=correlation_id(request),
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/storage/orphans/cleanup", responses={200: {"model": CleanupResult}})
def cleanup_orphans(
    request: Request,
    body: OrphanCleanupRequest,
    identity: OperatorIdentity = Depends(require_roles("admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        result = dict(
            service(request).cleanup_orphan_inventory(
                body.inventory.model_dump(mode="json", by_alias=True),
                body.approval.model_dump(mode="json", by_alias=True) if body.approval else None,
                operator_id=identity.operator_id,
                actor_role=identity.role,
                dry_run=body.dry_run,
                correlation_id=correlation_id(request),
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/storage/ingestion/sweep", responses={200: {"model": SweepResult}})
def sweep_ingestion(
    request: Request,
    identity: OperatorIdentity = Depends(require_roles("admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        result = dict(
            service(request).sweep_expired_ingestion(
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/storage/assets/{asset_id}/verify", responses={200: {"model": VerifyResult}})
def verify_asset(
    request: Request,
    asset_id: str,
    identity: OperatorIdentity = Depends(require_roles("reviewer", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        return dict(
            service(request).verify_asset_integrity(
                asset_id,
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
            )
        )
    except Exception as exc:
        raise translate_error(exc) from exc
