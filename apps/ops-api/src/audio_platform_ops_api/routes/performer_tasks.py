from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import Page, PerformerTask
from ..schemas import PerformerTaskCreate
from ..security import OperatorIdentity, require_roles
from .common import page_args, require_idempotency, service, translate_error

router = APIRouter(prefix="/performers/tasks", tags=["performers"])


@router.get("", responses={200: {"model": Page[PerformerTask]}})
def list_tasks(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    song_id: str | None = None,
    state: str | None = None,
    performer_id: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request)
            .page_performer_tasks(
                limit=limit,
                cursor=cursor,
                song_id=song_id,
                state=state,
                performer_id=performer_id,
            )
            .as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{task_id}", responses={200: {"model": PerformerTask}})
def get_task(
    request: Request,
    task_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).performer_task(task_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("", status_code=201, responses={201: {"model": PerformerTask}})
def create_task(
    request: Request,
    body: PerformerTaskCreate,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        result = service(request).execute_with_audit(
            lambda command: command.create_performer_task(
                operator_id=identity.operator_id,
                song_id=body.song_id,
                performer_ref=body.performer_ref,
                rights_evidence_ref=body.rights_evidence_ref,
                due_at=body.due_at,
                idempotency_key=key,
            ),
            operator_id=identity.operator_id,
            action="performer.task.create",
            resource_type="performer_task",
        )
        return dict(result)
    except Exception as exc:
        raise translate_error(exc) from exc
