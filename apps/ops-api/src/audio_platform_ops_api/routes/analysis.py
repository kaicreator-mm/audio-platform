from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..audit import correlation_id
from ..jobs import enqueue_job
from ..response_models import JobReceipt
from ..schemas import AnalysisRequest, CanonicalizationRequest
from ..security import OperatorIdentity, require_roles
from .common import require_idempotency, service, translate_error

router = APIRouter(tags=["analysis"])


@router.post("/canonicalize", status_code=202, responses={202: {"model": JobReceipt}})
def canonicalize(
    request: Request,
    body: CanonicalizationRequest,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        app_service = service(request)
        job = app_service.execute_with_audit(
            lambda command: command.request_canonicalization(
                song_id=body.song_id,
                input_version_id=body.input_version_id,
                operator_id=identity.operator_id,
                idempotency_key=key,
                correlation_id=correlation_id(request),
            ),
            operator_id=identity.operator_id,
            action="audio.canonicalize.request",
            resource_type="job",
        )
        enqueue_job(request, app_service, job["id"])
        return {
            "job_id": job["id"],
            "state": "queued",
            "correlation_id": request.state.correlation_id,
        }
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/analysis", status_code=202, responses={202: {"model": JobReceipt}})
def request_analysis(
    request: Request,
    body: AnalysisRequest,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        app_service = service(request)
        job = app_service.execute_with_audit(
            lambda command: command.request_analysis(
                song_id=body.song_id,
                input_version_id=body.input_version_id,
                analyzer_kind=body.analyzer_kind,
                parameters=body.parameters,
                operator_id=identity.operator_id,
                idempotency_key=key,
                correlation_id=correlation_id(request),
            ),
            operator_id=identity.operator_id,
            action="analysis.request",
            resource_type="job",
            details={"kind": body.analyzer_kind},
        )
        enqueue_job(request, app_service, job["id"])
        return {
            "job_id": job["id"],
            "state": "queued",
            "correlation_id": request.state.correlation_id,
        }
    except Exception as exc:
        raise translate_error(exc) from exc
