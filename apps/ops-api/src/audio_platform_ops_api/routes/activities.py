from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import Activity, Page
from ..security import OperatorIdentity, require_roles
from .common import page_args, service, translate_error

router = APIRouter(prefix="/activities", tags=["activities"])


@router.get("", responses={200: {"model": Page[Activity]}})
def list_activities(
    request: Request,
    song_id: str,
    limit: int = 50,
    cursor: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request).page_activities(limit=limit, cursor=cursor, song_id=song_id).as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{activity_id}", responses={200: {"model": Activity}})
def get_activity(
    request: Request,
    activity_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).activity(activity_id))
    except Exception as exc:
        raise translate_error(exc) from exc
