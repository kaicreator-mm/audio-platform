from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import Operator, Page
from ..security import OperatorIdentity, require_roles
from .common import page_args, service, translate_error

router = APIRouter(prefix="/operators", tags=["operators"])


@router.get("", responses={200: {"model": Page[Operator]}})
def list_operators(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    role: str | None = None,
    disabled: bool | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request)
            .page_operators(limit=limit, cursor=cursor, role=role, disabled=disabled)
            .as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{operator_id}", responses={200: {"model": Operator}})
def get_operator(
    request: Request,
    operator_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).operator(operator_id))
    except Exception as exc:
        raise translate_error(exc) from exc
