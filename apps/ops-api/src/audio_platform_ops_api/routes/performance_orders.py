from __future__ import annotations

from typing import Any

from burmese_music.application import CreatePerformanceOrder
from fastapi import APIRouter, Depends, Request

from ..response_models import Page, PerformanceOrder
from ..schemas import PerformanceOrderCreate, PerformanceOrderTransition
from ..security import OperatorIdentity, require_roles
from .common import page_args, require_idempotency, service, translate_error

router = APIRouter(prefix="/performance-orders", tags=["performance-orders"])


@router.get("", responses={200: {"model": Page[PerformanceOrder]}})
def list_orders(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    version_id: str | None = None,
    state: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request)
            .page_performance_orders(limit=limit, cursor=cursor, version_id=version_id, state=state)
            .as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{order_id}", responses={200: {"model": PerformanceOrder}})
def get_order(
    request: Request,
    order_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).performance_order(order_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("", status_code=201, responses={201: {"model": PerformanceOrder}})
def create_order(
    request: Request,
    body: PerformanceOrderCreate,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        result = service(request).execute_with_audit(
            lambda command: CreatePerformanceOrder(
                operator_id=identity.operator_id,
                version_id=body.version_id,
                assignments=[item.model_dump(mode="json") for item in body.assignments],
                performer_task_id=body.performer_task_id,
                clone_licence_id=body.clone_licence_id,
                idempotency_key=key,
            ).execute(command),
            operator_id=identity.operator_id,
            action="performance_order.create",
            resource_type="performance_order",
        )
        return dict(result)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/{order_id}/transition", responses={200: {"model": PerformanceOrder}})
def transition_order(
    request: Request,
    order_id: str,
    body: PerformanceOrderTransition,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        return dict(
            service(request).execute_with_audit(
                lambda command: command.transition_performance_order(
                    order_id, body.next_state, expected_revision=body.expected_revision
                ),
                operator_id=identity.operator_id,
                action="performance_order.transition",
                resource_type="performance_order",
                resource_id=order_id,
                details={
                    "next_state": body.next_state,
                    "expected_revision": body.expected_revision,
                },
            )
        )
    except Exception as exc:
        raise translate_error(exc) from exc


__all__ = ["router"]
