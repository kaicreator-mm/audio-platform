from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..audit import correlation_id
from ..response_models import JobReceipt, Page, Song
from ..schemas import SongCreate
from ..security import OperatorIdentity, require_roles
from .common import page_args, require_idempotency, service, translate_error

router = APIRouter(prefix="/songs", tags=["songs"])


@router.post("", status_code=201, responses={201: {"model": Song}})
def create_song(
    request: Request,
    body: SongCreate,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        app_service = service(request)
        result = dict(
            app_service.execute_with_audit(
                lambda command: command.create_song(
                    body.title,
                    identity.operator_id,
                    idempotency_key=request.headers["Idempotency-Key"],
                ),
                operator_id=identity.operator_id,
                action="song.create",
                resource_type="song",
                details={"title": body.title},
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("", responses={200: {"model": Page[Song]}})
def list_songs(
    request: Request,
    limit: int = 50,
    cursor: str | None = None,
    q: str | None = None,
    status: str | None = None,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        limit, cursor = page_args(limit, cursor)
        return (
            service(request)
            .list_songs(limit=limit, cursor=cursor, query=q, status=status)
            .as_dict()
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{song_id}", responses={200: {"model": Song}})
def get_song(
    request: Request,
    song_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).get_song(song_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/scan", status_code=202, responses={202: {"model": JobReceipt}})
def scan(
    request: Request, identity: OperatorIdentity = Depends(require_roles("operator", "admin"))
) -> dict[str, Any]:
    from ..jobs import enqueue_job

    key = require_idempotency(request)
    try:
        app_service = service(request)
        job = app_service.execute_with_audit(
            lambda command: command.repository.create_job(
                kind="library.scan",
                queue="analysis",
                payload={"source_root": str(command.source_root)},
                requested_by=identity.operator_id,
                idempotency_key=key,
                correlation_id=correlation_id(request),
                max_attempts=1,
            ),
            operator_id=identity.operator_id,
            action="library.scan",
            resource_type="job",
            details={"source": "configured_read_only_root"},
        )
        enqueue_job(request, app_service, job["id"])
        return {
            "job_id": job["id"],
            "state": "queued",
            "correlation_id": request.state.correlation_id,
        }
    except Exception as exc:
        raise translate_error(exc) from exc
