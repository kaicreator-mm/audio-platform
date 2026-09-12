from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Request

from ..response_models import EvalRun, Page, Rating
from ..schemas import EvalCloseRequest, EvalRunCreate
from ..security import OperatorIdentity, require_roles
from .common import page_args, require_idempotency, service, translate_error

router = APIRouter(prefix="/eval/runs", tags=["evaluation"])


@router.post("", status_code=201, responses={201: {"model": EvalRun}})
def create_run(
    request: Request,
    body: EvalRunCreate,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.create_eval_run(
                    spec_id=body.spec_id,
                    spec_hash=body.spec_hash,
                    candidate=body.candidate,
                    dataset_hash=body.dataset_hash,
                    operator_id=identity.operator_id,
                    idempotency_key=key,
                ),
                operator_id=identity.operator_id,
                action="eval.run.create",
                resource_type="eval_run",
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("", responses={200: {"model": Page[EvalRun]}})
def list_runs(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    state: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return service(request).page_eval_runs(limit=limit, cursor=cursor, state=state).as_dict()
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{run_id}", responses={200: {"model": EvalRun}})
def get_run(
    request: Request,
    run_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).eval_run(run_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/{run_id}/close", responses={200: {"model": EvalRun}})
def close_run(
    request: Request,
    run_id: str,
    body: EvalCloseRequest,
    identity: OperatorIdentity = Depends(require_roles("reviewer", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.close_eval_run(run_id, body.expected_state),
                operator_id=identity.operator_id,
                action="eval.run.close",
                resource_type="eval_run",
                resource_id=run_id,
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/{run_id}/ratings", status_code=201, responses={201: {"model": Rating}})
def rating(
    request: Request,
    run_id: str,
    body: dict[str, Any] = Body(...),
    identity: OperatorIdentity = Depends(require_roles("reviewer", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    from ..schemas import RatingCreate

    try:
        validated = RatingCreate.model_validate(body)
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.submit_rating(
                    run_id,
                    validated.item_id,
                    validated.metric_id,
                    validated.value,
                    identity.operator_id,
                ),
                operator_id=identity.operator_id,
                action="eval.rating.create",
                resource_type="eval_run",
                resource_id=run_id,
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc
