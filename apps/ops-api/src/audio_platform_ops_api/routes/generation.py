from __future__ import annotations

from typing import Any

from burmese_music.application import RequestGeneration
from fastapi import APIRouter, Depends, Request

from ..audit import correlation_id
from ..jobs import enqueue_job
from ..response_models import JobReceipt
from ..schemas import GenerationRequest
from ..security import OperatorIdentity, require_roles
from .common import require_idempotency, service, translate_error

router = APIRouter(tags=["generation"])


@router.post("/generation", status_code=202, responses={202: {"model": JobReceipt}})
def request_generation(
    request: Request,
    body: GenerationRequest,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        app_service = service(request)
        job = app_service.execute_with_audit(
            lambda command: RequestGeneration(
                operator_id=identity.operator_id,
                song_id=body.song_id,
                use_case=body.use_case,
                provider_id=body.provider_id,
                model_id=body.model_id,
                evidence_key=body.evidence_key,
                parameters=body.parameters,
                idempotency_key=key,
                correlation_id=correlation_id(request),
            ).execute(command),
            operator_id=identity.operator_id,
            action="generation.request",
            resource_type="job",
            details={
                "provider_id": body.provider_id,
                "model_id": body.model_id,
                "use_case": body.use_case,
            },
        )
        enqueue_job(request, app_service, str(job["id"]))
        return {
            "job_id": job["id"],
            "state": "queued",
            "correlation_id": request.state.correlation_id,
        }
    except Exception as exc:
        raise translate_error(exc) from exc


__all__ = ["router"]
