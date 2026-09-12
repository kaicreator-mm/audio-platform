from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import Evidence, EvidenceExport, Page
from ..security import OperatorIdentity, require_roles
from .common import page_args, require_idempotency, service, translate_error

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("", responses={200: {"model": Page[Evidence]}})
def list_evidence(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    spec_id: str | None = None,
    candidate: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request)
            .page_evidence(limit=limit, cursor=cursor, spec_id=spec_id, candidate=candidate)
            .as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{run_id}", responses={200: {"model": Evidence}})
def get_evidence(
    request: Request,
    run_id: str,
    spec_id: str | None = None,
    spec_hash: str | None = None,
    candidate: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(
            service(request).evidence(
                run_id, spec_id=spec_id, spec_hash=spec_hash, candidate=candidate
            )
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post(
    "/{run_id}/exports",
    responses={200: {"model": EvidenceExport}},
)
def export_evidence(
    request: Request,
    run_id: str,
    body: dict[str, Any],
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        service(request).evidence(
            run_id,
            spec_id=body.get("spec_id"),
            spec_hash=body.get("spec_hash"),
            candidate=body.get("candidate"),
        )
        raise __import__(
            "burmese_music.application", fromlist=["CapabilityUnavailable"]
        ).CapabilityUnavailable("evidence export is unavailable without a durable evidence object")
    except Exception as exc:
        raise translate_error(exc) from exc
