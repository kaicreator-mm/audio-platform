from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..response_models import Benchmark, Page
from ..security import OperatorIdentity, require_roles
from .common import page_args, service, translate_error

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])


@router.get("", responses={200: {"model": Page[Benchmark]}})
def list_benchmarks(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return service(request).page_benchmarks(limit=limit, cursor=cursor).as_dict()
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{profile_id}", responses={200: {"model": Benchmark}})
def get_benchmark(
    request: Request,
    profile_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).benchmark(profile_id))
    except Exception as exc:
        raise translate_error(exc) from exc
