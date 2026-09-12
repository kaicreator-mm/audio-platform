from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import Operation, Page
from ..security import OperatorIdentity, require_roles
from .common import page_args, service, translate_error

router = APIRouter(prefix="/operations", tags=["operations"])


@router.get("", responses={200: {"model": Page[Operation]}})
def list_operations(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    song_id: str | None = None,
    type: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request)
            .page_operations(limit=limit, cursor=cursor, song_id=song_id, operation_type=type)
            .as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{operation_id}", responses={200: {"model": Operation}})
def get_operation(
    request: Request,
    operation_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).operation(operation_id))
    except Exception as exc:
        raise translate_error(exc) from exc
