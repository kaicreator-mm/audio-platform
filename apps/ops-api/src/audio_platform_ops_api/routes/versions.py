from __future__ import annotations

from typing import Any

from burmese_music.application import export_asset
from fastapi import APIRouter, Depends, Request

from ..response_models import ExportReceipt, Song, Version, VersionComparison, VersionGraph
from ..schemas import ExportRequest, FinalizeRequest, SelectVersionRequest
from ..security import OperatorIdentity, require_roles
from .common import public_version, require_idempotency, service, translate_error

router = APIRouter(tags=["versions"])


@router.get("/songs/{song_id}/versions", responses={200: {"model": VersionGraph}})
def versions(
    request: Request,
    song_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        value = dict(service(request).versions_for_song(song_id))
        value["nodes"] = [
            {**node, "version": public_version(node["version"])} for node in value.get("nodes", [])
        ]
        return value
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/versions/{version_id}", responses={200: {"model": Version}})
def version(
    request: Request,
    version_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return public_version(service(request).get_version(version_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get(
    "/versions/{version_id}/compare/{other_version_id}",
    responses={200: {"model": VersionComparison}},
)
def compare(
    request: Request,
    version_id: str,
    other_version_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).compare_versions(version_id, other_version_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/songs/{song_id}/versions/{version_id}/select", responses={200: {"model": Song}})
def select_version(
    request: Request,
    song_id: str,
    version_id: str,
    body: SelectVersionRequest,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.select_version(
                    song_id, version_id, body.expected_song_revision
                ),
                operator_id=identity.operator_id,
                action="version.select",
                resource_type="song",
                resource_id=song_id,
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/versions/{version_id}/finalize", responses={200: {"model": Version}})
def finalize(
    request: Request,
    version_id: str,
    body: FinalizeRequest,
    identity: OperatorIdentity = Depends(require_roles("reviewer", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.finalize_version(version_id, body.expected_state),
                operator_id=identity.operator_id,
                action="version.finalize",
                resource_type="version",
                resource_id=version_id,
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/versions/{version_id}/exports", responses={200: {"model": ExportReceipt}})
def export_version(
    request: Request,
    version_id: str,
    body: ExportRequest,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        intent = app_service.execute_with_audit(
            lambda command: export_asset(
                command,
                operator_id=identity.operator_id,
                version_id=version_id,
                asset_role=body.asset_role,
                disposition=body.disposition,
            ),
            operator_id=identity.operator_id,
            action="version.export",
            resource_type="version",
            resource_id=version_id,
            details={"disposition": body.disposition},
        )
        return {
            "asset_id": intent.asset_id,
            "download_url": f"/api/assets/{intent.asset_id}/download",
            "expires_at": intent.expires_at,
        }
    except Exception as exc:
        raise translate_error(exc) from exc
