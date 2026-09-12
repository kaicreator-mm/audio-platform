from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import Page, QcResult
from ..schemas import QcSubmitRequest
from ..security import OperatorIdentity, require_roles
from .common import page_args, require_idempotency, service, translate_error

router = APIRouter(tags=["quality-control"])


@router.post("/qc", status_code=201, responses={201: {"model": QcResult}})
def submit_qc(
    request: Request,
    body: QcSubmitRequest,
    identity: OperatorIdentity = Depends(require_roles("reviewer", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        result = service(request).execute_with_audit(
            lambda command: command.submit_qc(
                operator_id=identity.operator_id,
                version_id=body.version_id,
                checks=body.checks,
                idempotency_key=key,
            ),
            operator_id=identity.operator_id,
            action="qc.result.submit",
            resource_type="qc_result",
        )
        return dict(result)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/qc", responses={200: {"model": Page[QcResult]}})
def list_qc(
    request: Request,
    version_id: str,
    limit: int = 50,
    cursor: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request)
            .page_qc_results(version_id=version_id, limit=limit, cursor=cursor)
            .as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/qc/{result_id}", responses={200: {"model": QcResult}})
def get_qc(
    request: Request,
    result_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).qc_result(result_id))
    except Exception as exc:
        raise translate_error(exc) from exc
