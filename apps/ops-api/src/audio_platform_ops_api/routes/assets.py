from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse

from ..audit import correlation_id
from ..response_models import (
    Asset,
    AssetAnalysis,
    ImportReceipt,
    UploadPartReceipt,
    UploadSession,
    UploadWriteReceipt,
    Waveform,
)
from ..schemas import UploadImport, UploadSessionCreate
from ..security import OperatorIdentity, require_roles
from .common import public_asset, public_version, require_idempotency, service, translate_error

router = APIRouter(prefix="/assets", tags=["assets"])


@router.post("/upload-sessions", status_code=201, responses={201: {"model": UploadSession}})
def create_upload_session(
    request: Request,
    body: UploadSessionCreate,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    key = require_idempotency(request)
    try:
        result = dict(
            service(request).create_upload_session(
                song_id=body.song_id,
                filename=body.filename,
                media_type=body.media_type,
                size_bytes=body.size_bytes,
                content_hash=body.content_hash,
                multipart=body.multipart,
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
                idempotency_key=key,
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.put(
    "/uploads/{upload_id}",
    status_code=201,
    responses={201: {"model": UploadWriteReceipt}},
)
async def write_upload(
    request: Request,
    upload_id: str,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    if not x_upload_token:
        raise HTTPException(
            status_code=401,
            detail={"code": "unauthenticated", "message": "upload capability required"},
        )
    try:
        result = dict(
            await service(request).write_upload_stream(
                upload_id,
                request.stream(),
                x_upload_token,
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.put(
    "/uploads/{upload_id}/parts/{part_number}",
    status_code=201,
    responses={201: {"model": UploadPartReceipt}},
)
async def write_upload_part(
    request: Request,
    upload_id: str,
    part_number: int,
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    if not x_upload_token:
        raise HTTPException(
            status_code=401,
            detail={"code": "unauthenticated", "message": "upload capability required"},
        )
    try:
        result = dict(
            await service(request).write_upload_part_stream(
                upload_id,
                part_number,
                request.stream(),
                x_upload_token,
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
            )
        )
        return result
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/imports", status_code=201, responses={201: {"model": ImportReceipt}})
def import_upload(
    request: Request,
    body: UploadImport,
    identity: OperatorIdentity = Depends(require_roles("operator", "admin")),
) -> dict[str, Any]:
    require_idempotency(request)
    try:
        result = dict(
            service(request).import_upload(
                upload_id=body.upload_id,
                completed_parts=body.completed_parts,
                operator_id=identity.operator_id,
                correlation_id=correlation_id(request),
            )
        )
        return {
            "asset": public_asset(result["asset"]),
            "version": public_version(result["version"]),
        }
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{asset_id}", responses={200: {"model": Asset}})
def get_asset(
    request: Request,
    asset_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return public_asset(service(request).get_asset(asset_id))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{asset_id}/download")
def download(
    request: Request,
    asset_id: str,
    range_header: str | None = Header(default=None, alias="Range"),
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> Response:
    try:
        asset = service(request).get_asset(asset_id)
        path = service(request).local_asset_path(asset_id)
        if range_header:
            start, end = _parse_range(range_header, int(asset["size_bytes"]))
            body = service(request).read_asset_range(asset_id, start, end)
            return Response(
                content=body,
                status_code=206,
                media_type=asset.get("media_type", "application/octet-stream"),
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {start}-{end - 1}/{asset['size_bytes']}",
                    "Content-Length": str(len(body)),
                },
            )
        if path is None:
            stream = service(request).iter_asset_bytes(asset_id)
            return StreamingResponse(
                stream,
                media_type=asset.get("media_type", "application/octet-stream"),
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Disposition": f'inline; filename="{asset_id}"',
                },
            )
        return FileResponse(
            path,
            media_type=asset.get("media_type", "application/octet-stream"),
            filename=Path(path).name,
        )
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise translate_error(
            __import__("burmese_music.application", fromlist=["NotFound"]).NotFound(
                "asset source was not found"
            )
        ) from exc
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/{asset_id}/analysis", responses={200: {"model": AssetAnalysis}})
def analysis(
    request: Request,
    asset_id: str,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).analysis_for_asset(asset_id))
    except Exception as exc:
        raise translate_error(exc) from exc


def _parse_range(value: str, size: int) -> tuple[int, int]:
    if not value.startswith("bytes=") or "," in value:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_request", "message": "only one bytes range is supported"},
        )
    raw = value.removeprefix("bytes=").strip()
    if "-" not in raw:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_request", "message": "Range header is invalid"},
        )
    first, last = raw.split("-", 1)
    try:
        if not first:
            suffix = int(last)
            if suffix <= 0:
                raise ValueError
            start = max(0, size - suffix)
            end = size
        else:
            start = int(first)
            end = int(last) + 1 if last else size
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_request", "message": "Range header is invalid"},
        ) from exc
    if start < 0 or end <= start or start >= size or end > size:
        raise HTTPException(
            status_code=416,
            detail={"code": "invalid_request", "message": "Range is outside the asset"},
        )
    if end - start > 64 * 1024 * 1024:
        raise HTTPException(
            status_code=416,
            detail={"code": "invalid_request", "message": "requested range is too large"},
        )
    return start, end


@router.get("/{asset_id}/waveform", responses={200: {"model": Waveform}})
def waveform(
    request: Request,
    asset_id: str,
    max_points: int = 2000,
    _identity: OperatorIdentity = Depends(require_roles("viewer", "operator", "reviewer", "admin")),
) -> dict[str, Any]:
    try:
        return dict(service(request).waveform(asset_id, max_points))
    except Exception as exc:
        raise translate_error(exc) from exc
