"""Harness registry HTTP surface (P0-09).

Transport only: auth, request schemas, error mapping. Every registry decision
is delegated to the application use cases on ``container.harness``; routes
never touch repositories, the store or the ``LibraryService`` locator
(acceptance criteria). The error taxonomy mapped here is the one the
application package re-exports (the ``audio_harness`` port/aliasing errors
plus the use-case errors).
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request

from ..application.harness import (
    AliasConflictError,
    DuplicateRecordError,
    HarnessCompileError,
    HarnessEntityNotFoundError,
    HarnessRegistryService,
    MissingSnapshotError,
    UnknownAliasError,
    UnresolvableVersionError,
    VersionTransitionConflictError,
)
from ..response_models import (
    HarnessAliasAuditEntry,
    HarnessAliasEntry,
    HarnessAliasResolution,
    HarnessCompileReceipt,
    HarnessPackageEntry,
    HarnessPin,
    HarnessSnapshot,
    HarnessSnapshotSummary,
    HarnessVersion,
    Page,
)
from ..schemas import HarnessCompileRequest, HarnessPromoteAliasRequest
from ..security import OperatorIdentity, require_roles
from .common import require_idempotency

router = APIRouter(prefix="/harness", tags=["harness"])

AliasKindParam = Literal["active", "shadow", "candidate"]
_READERS = ("viewer", "operator", "reviewer", "admin")


def harness(request: Request) -> HarnessRegistryService:
    """The Harness application use cases (never the repositories)."""
    return request.app.state.container.harness


def _translate(exc: Exception) -> HTTPException:
    """Map the Harness error taxonomy onto the platform error envelope."""

    if isinstance(exc, HarnessEntityNotFoundError):
        return HTTPException(status_code=404, detail={"code": "not_found", "message": str(exc)})
    if isinstance(exc, HarnessCompileError):
        return HTTPException(
            status_code=422, detail={"code": "compile_rejected", "message": str(exc)}
        )
    if isinstance(exc, UnknownAliasError):
        return HTTPException(status_code=404, detail={"code": "unknown_alias", "message": str(exc)})
    if isinstance(exc, UnresolvableVersionError):
        return HTTPException(
            status_code=409, detail={"code": "unresolvable_version", "message": str(exc)}
        )
    if isinstance(exc, MissingSnapshotError):
        return HTTPException(
            status_code=409, detail={"code": "missing_snapshot", "message": str(exc)}
        )
    if isinstance(exc, AliasConflictError):
        return HTTPException(
            status_code=409, detail={"code": "alias_revision_conflict", "message": str(exc)}
        )
    if isinstance(exc, VersionTransitionConflictError):
        return HTTPException(
            status_code=409, detail={"code": "version_status_conflict", "message": str(exc)}
        )
    if isinstance(exc, DuplicateRecordError):
        return HTTPException(
            status_code=409, detail={"code": "duplicate_record", "message": str(exc)}
        )
    if isinstance(exc, KeyError):
        # ``move_alias`` signals an unknown target version this way.
        return HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": f"{exc.args[0]!r} does not exist"},
        )
    if isinstance(exc, ValueError):
        # Frozen-contract payload violations (ContractValidationError /
        # SchemaVersionError are ValueError subclasses).
        return HTTPException(
            status_code=400, detail={"code": "invalid_request", "message": str(exc)}
        )
    # Registry corruption (e.g. SnapshotIntegrityError) and unknown failures
    # must reach the global unhandled handler so the trace lands in the
    # structured server log; the client keeps the generic 500 envelope.
    raise exc


@router.get("/packages", responses={200: {"model": Page[HarnessPackageEntry]}})
def list_harness_packages(
    request: Request,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return {"items": harness_service.list_packages(), "next_cursor": None}
    except Exception as exc:
        raise _translate(exc) from exc


@router.get("/packages/{package_id}", responses={200: {"model": HarnessPackageEntry}})
def get_harness_package(
    request: Request,
    package_id: str,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return harness_service.get_package(package_id)
    except Exception as exc:
        raise _translate(exc) from exc


@router.get("/packages/{package_id}/versions", responses={200: {"model": Page[HarnessVersion]}})
def list_harness_versions(
    request: Request,
    package_id: str,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return {"items": harness_service.list_versions(package_id), "next_cursor": None}
    except Exception as exc:
        raise _translate(exc) from exc


@router.get("/packages/{package_id}/versions/{version}", responses={200: {"model": HarnessVersion}})
def get_harness_version(
    request: Request,
    package_id: str,
    version: str,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return harness_service.get_version(package_id, version)
    except Exception as exc:
        raise _translate(exc) from exc


@router.get(
    "/packages/{package_id}/snapshots",
    responses={200: {"model": Page[HarnessSnapshotSummary]}},
)
def list_harness_snapshots(
    request: Request,
    package_id: str,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return {"items": harness_service.list_snapshots(package_id), "next_cursor": None}
    except Exception as exc:
        raise _translate(exc) from exc


@router.get("/snapshots/{snapshot_id}", responses={200: {"model": HarnessSnapshot}})
def get_harness_snapshot(
    request: Request,
    snapshot_id: str,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return harness_service.get_snapshot(snapshot_id)
    except Exception as exc:
        raise _translate(exc) from exc


@router.get("/packages/{package_id}/aliases", responses={200: {"model": Page[HarnessAliasEntry]}})
def list_harness_aliases(
    request: Request,
    package_id: str,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return {"items": harness_service.list_aliases(package_id), "next_cursor": None}
    except Exception as exc:
        raise _translate(exc) from exc


@router.get(
    "/packages/{package_id}/aliases/{alias_kind}",
    responses={200: {"model": HarnessAliasResolution}},
)
def get_harness_alias(
    request: Request,
    package_id: str,
    alias_kind: AliasKindParam,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return harness_service.get_alias(package_id, alias_kind)
    except Exception as exc:
        raise _translate(exc) from exc


@router.get(
    "/packages/{package_id}/aliases/{alias_kind}/audit",
    responses={200: {"model": Page[HarnessAliasAuditEntry]}},
)
def get_harness_alias_audit(
    request: Request,
    package_id: str,
    alias_kind: AliasKindParam,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return {"items": harness_service.alias_audit(package_id, alias_kind), "next_cursor": None}
    except Exception as exc:
        raise _translate(exc) from exc


@router.get(
    "/packages/{package_id}/aliases/{alias_kind}/resolve",
    responses={200: {"model": HarnessPin}},
)
def resolve_harness_alias(
    request: Request,
    package_id: str,
    alias_kind: AliasKindParam,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles(*_READERS)),
) -> dict[str, Any]:
    try:
        return harness_service.resolve(package_id, alias_kind)
    except Exception as exc:
        raise _translate(exc) from exc


@router.post(
    "/packages/{package_id}/versions/{version}/compile",
    responses={200: {"model": HarnessCompileReceipt}},
)
def compile_harness_version(
    request: Request,
    package_id: str,
    version: str,
    body: HarnessCompileRequest,
    harness_service: HarnessRegistryService = Depends(harness),
    _identity: OperatorIdentity = Depends(require_roles("operator", "reviewer", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        return harness_service.compile_version(
            package_id,
            version,
            snapshot_id=body.snapshot_id,
            primitives=body.primitives,
            rules=body.rules,
            required_tools=body.required_tools,
            tool_catalog=body.tool_catalog,
            compiled_at=body.compiled_at,
            compiler_version=body.compiler_version,
        )
    except Exception as exc:
        raise _translate(exc) from exc


@router.post(
    "/packages/{package_id}/aliases/{alias_kind}",
    responses={200: {"model": HarnessAliasEntry}},
)
def promote_harness_alias(
    request: Request,
    package_id: str,
    alias_kind: AliasKindParam,
    body: HarnessPromoteAliasRequest,
    identity: OperatorIdentity = Depends(require_roles("reviewer", "admin")),
    harness_service: HarnessRegistryService = Depends(harness),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        return harness_service.promote_alias(
            package_id,
            alias_kind,
            version_id=body.version_id,
            expected_revision=body.expected_revision,
            moved_by=identity.operator_id,
        )
    except Exception as exc:
        raise _translate(exc) from exc
