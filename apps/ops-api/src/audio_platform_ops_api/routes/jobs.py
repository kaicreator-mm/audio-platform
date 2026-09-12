from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..audit import correlation_id
from ..jobs import enqueue_job
from ..response_models import Job, JobReceipt, Page
from ..schemas import ReasonRequest
from ..security import OperatorIdentity, require_roles
from .common import page_args, require_idempotency, service, translate_error

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", responses={200: {"model": Page[Job]}})
def list_jobs(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    state: str | None = None,
    kind: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request).list_jobs(limit=limit, cursor=cursor, state=state, kind=kind).as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{job_id}", responses={200: {"model": Job}})
def get_job(
    request: Request,
    job_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).get_job(job_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/{job_id}/cancel", responses={200: {"model": Job}})
def cancel_job(
    request: Request,
    job_id: str,
    body: ReasonRequest,
    identity: OperatorIdentity = Depends(require_roles("admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.cancel_job(job_id, body.reason),
                operator_id=identity.operator_id,
                action="job.cancel",
                resource_type="job",
                resource_id=job_id,
                details={"reason": body.reason},
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/{job_id}/retry", status_code=202, responses={202: {"model": JobReceipt}})
def retry_job(
    request: Request,
    job_id: str,
    body: ReasonRequest,
    identity: OperatorIdentity = Depends(require_roles("admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        result = app_service.execute_with_audit(
            lambda command: command.retry_job(
                job_id,
                body.reason,
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
            ),
            operator_id=identity.operator_id,
            action="job.retry",
            resource_type="job",
            resource_id=job_id,
            details={"reason": body.reason},
        )
        enqueue_job(request, app_service, job_id)
        return {
            "job_id": result["id"],
            "state": result["state"],
            "correlation_id": request.state.correlation_id,
        }
    except Exception as exc:
        raise translate_error(exc) from exc
