"""Create-upload-session ingestion handler."""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from adapters.storage import CapabilityUnavailable as ObjectCapabilityUnavailable
from adapters.storage import upload_key

from burmese_music.application.ingestion._common import (
    MAX_UPLOAD_SIZE,
    restore_multipart_upload_state,
    upload_token_hash,
)

from ..errors import ApplicationConflict, CapabilityUnavailable, HumanGateRequired, InvalidRequest


def _new_upload_id(prefix: str) -> str:
    # Imported lazily: library.py imports this module during its own load, so
    # a module-level import would form an import cycle.
    from burmese_music.application.library import new_id

    return new_id(prefix)


def _timestamp(value: datetime) -> str:
    from burmese_music.application.library import timestamp

    return timestamp(value)


def _upload_session_response(
    service: Any, session: Mapping[str, Any], upload_token: str
) -> Mapping[str, Any]:
    """Rebuild a capability response for an idempotent session replay."""

    from adapters.storage import CapabilityUnavailable as ObjectCapabilityUnavailable
    from adapters.storage.s3 import MAX_MULTIPART_PARTS, PART_SIZE

    media_type = str(session["media_type"])
    upload_id = str(session["id"])
    multipart = bool(session.get("multipart"))
    requests: list[dict[str, Any]] = []
    if multipart:
        part_size = PART_SIZE
        count = min(
            MAX_MULTIPART_PARTS,
            (int(session["size_bytes"]) + part_size - 1) // part_size,
        )
        provider_id = session.get("multipart_upload_id")
        if isinstance(provider_id, str) and provider_id:
            restore_multipart_upload_state(service, session, provider_id)
        for part_number in range(1, count + 1):
            try:
                if not isinstance(provider_id, str) or not provider_id:
                    raise ObjectCapabilityUnavailable("multipart provider session missing")
                signed = service.object_store.presign_part(provider_id, part_number)
                requests.append(
                    {
                        "part_number": part_number,
                        "method": signed.method,
                        "url": signed.url,
                        "headers": dict(signed.headers),
                    }
                )
            except ObjectCapabilityUnavailable:
                requests.append(
                    {
                        "part_number": part_number,
                        "method": "PUT",
                        "url": f"/api/assets/uploads/{upload_id}/parts/{part_number}",
                        "headers": {
                            "X-Upload-Token": upload_token,
                            "Content-Type": media_type,
                        },
                    }
                )
        object_uri = session.get("object_uri") or service.object_store.uri(
            str(session.get("bucket", "reference-ingestion")), str(session["object_key"])
        )
        return {
            "upload_id": upload_id,
            "mode": "multipart",
            "object_uri": object_uri,
            "requests": requests,
            "expires_at": session.get("expires_at"),
            "part_size": part_size,
            "max_parts": count,
            "content_hash": session.get("content_hash"),
            "size_bytes": session.get("size_bytes"),
            "completed_parts": session.get("completed_parts", []),
        }
    object_uri = session.get("object_uri") or service.object_store.uri(
        str(session.get("bucket", "reference-ingestion")), str(session["object_key"])
    )
    return {
        "upload_id": upload_id,
        "mode": "single",
        "object_uri": object_uri,
        "requests": [
            {
                "part_number": None,
                "method": "PUT",
                "url": f"/api/assets/uploads/{upload_id}",
                "headers": {"X-Upload-Token": upload_token, "Content-Type": media_type},
            }
        ],
        "expires_at": session.get("expires_at"),
        "part_size": None,
        "max_parts": 1,
        "content_hash": session.get("content_hash"),
        "size_bytes": session.get("size_bytes"),
    }


def create_upload_session(
    service: Any,
    *,
    song_id: str,
    filename: str,
    media_type: str,
    size_bytes: int,
    content_hash: str,
    multipart: bool,
    operator_id: str,
    correlation_id: str,
    idempotency_key: str | None = None,
) -> Mapping[str, Any]:
    service.get_song(song_id)
    if not filename or Path(filename).name != filename or "\x00" in filename:
        raise InvalidRequest("filename must be a single safe file name")
    if size_bytes < 0 or size_bytes > MAX_UPLOAD_SIZE:
        raise InvalidRequest("size_bytes is outside the supported range")
    if len(content_hash) != 64 or any(char not in "0123456789abcdef" for char in content_hash):
        raise InvalidRequest("content_hash must be a lowercase sha256")
    if not media_type.startswith("audio/"):
        raise InvalidRequest("media_type must be an audio media type")
    if multipart and size_bytes < 32 * 1024 * 1024:
        raise InvalidRequest("multipart uploads require at least 32 MiB")
    if multipart and not service.human_gates_enabled:
        raise HumanGateRequired(
            "multipart upload is unavailable until the storage capability gate is accepted"
        )
    upload_id = _new_upload_id("upload")
    if idempotency_key:
        digest = hashlib.sha256(
            f"create-upload:{operator_id}:{idempotency_key}".encode()
        ).hexdigest()[:32]
        upload_id = f"upload_{digest}"
        existing = service.repository.get_upload_session(upload_id)
        if existing is not None:
            identity = (
                existing.get("operator_id"),
                existing.get("song_id"),
                existing.get("filename"),
                existing.get("media_type"),
                existing.get("size_bytes"),
                existing.get("content_hash"),
                bool(existing.get("multipart")),
            )
            requested = (
                operator_id,
                song_id,
                filename,
                media_type,
                size_bytes,
                content_hash,
                bool(multipart),
            )
            if identity != requested:
                raise ApplicationConflict(
                    "idempotency key was already used with different upload content",
                    code="idempotency_conflict",
                )
            if existing.get("state") not in {"created", "uploading"}:
                raise ApplicationConflict(
                    "idempotent upload session is no longer writable", code="state_conflict"
                )
            upload_token = secrets.token_urlsafe(32)
            rotate = getattr(service.repository, "rotate_upload_token", None)
            if callable(rotate):
                service._run_db_with_audit(
                    lambda: rotate(upload_id, upload_token_hash(upload_token)),
                    operator_id=operator_id,
                    action="asset.upload_session.create",
                    resource_type="upload_session",
                    resource_id=upload_id,
                    correlation_id=correlation_id,
                    details={"multipart": bool(multipart), "replay": True},
                )
            return _upload_session_response(service, existing, upload_token)
    upload_token = secrets.token_urlsafe(32)
    upload_dir = service.data_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{upload_id}.part"
    object_key = upload_key(upload_id, content_hash)
    object_uri = service.object_store.uri("reference-ingestion", object_key)
    multipart_upload_id: str | None = None
    multipart_upload: Any = None
    if multipart:
        try:
            multipart_upload = service.object_store.create_multipart(
                "reference-ingestion",
                object_key,
                content_hash,
                size_bytes,
                media_type,
            )
        except ObjectCapabilityUnavailable as exc:
            raise CapabilityUnavailable(
                "multipart upload is unavailable for the configured object store"
            ) from exc
        multipart_upload_id = multipart_upload.multipart_upload_id
        object_uri = multipart_upload.uri
    if multipart:
        # The provider's expiry is the single durable expiry source for a
        # multipart session: recovery replays the exact stored value back
        # into restore_multipart, so the provider's metadata consistency
        # check stays idempotent across API restarts.
        provider_expires_at = getattr(multipart_upload, "expires_at", None)
        expires = (
            str(provider_expires_at)
            if isinstance(provider_expires_at, str) and provider_expires_at
            else _timestamp(datetime.now(UTC) + timedelta(minutes=15))
        )
    else:
        expires = _timestamp(datetime.now(UTC) + timedelta(minutes=15))
    try:
        service._run_db_with_audit(
            lambda: service.repository.create_upload_session(
                upload_id=upload_id,
                operator_id=operator_id,
                song_id=song_id,
                filename=filename,
                media_type=media_type,
                size_bytes=size_bytes,
                content_hash=content_hash,
                multipart=multipart,
                bucket="reference-ingestion",
                object_key=object_key,
                object_uri=object_uri,
                multipart_upload_id=multipart_upload_id,
                expires_at=expires,
                path=str(path),
                token_hash=upload_token_hash(upload_token),
                correlation_id=correlation_id,
            ),
            operator_id=operator_id,
            action="asset.upload_session.create",
            resource_type="upload_session",
            resource_id=upload_id,
            correlation_id=correlation_id,
            details={"multipart": bool(multipart), "replay": False},
        )
    except Exception:
        # Provider multipart creation precedes the durable DB row.  If the
        # row/audit transaction cannot commit, abort the provider session
        # best-effort so a failed request does not leak an unowned upload.
        if multipart_upload_id:
            try:
                service.object_store.abort_multipart(multipart_upload_id)
            except Exception:
                pass
        raise
    request_count = 1
    if multipart_upload is not None:
        part_size = int(multipart_upload.part_size)
        request_count = (size_bytes + part_size - 1) // part_size
        requests = []
        for part_number in range(1, request_count + 1):
            try:
                signed = service.object_store.presign_part(
                    multipart_upload.multipart_upload_id, part_number
                )
                request = {
                    "part_number": part_number,
                    "method": signed.method,
                    "url": signed.url,
                    "headers": dict(signed.headers),
                }
            except ObjectCapabilityUnavailable:
                request = {
                    "part_number": part_number,
                    "method": "PUT",
                    "url": f"/api/assets/uploads/{upload_id}/parts/{part_number}",
                    "headers": {
                        "X-Upload-Token": upload_token,
                        "Content-Type": media_type,
                    },
                }
            requests.append(request)
    else:
        part_size = None
        requests = [
            {
                "part_number": None,
                "method": "PUT",
                "url": f"/api/assets/uploads/{upload_id}",
                "headers": {"X-Upload-Token": upload_token, "Content-Type": media_type},
            }
        ]
    return {
        "upload_id": upload_id,
        "mode": "multipart" if multipart else "single",
        "object_uri": object_uri,
        "requests": requests,
        "expires_at": expires,
        "part_size": int(multipart_upload.part_size) if multipart_upload is not None else part_size,
        "max_parts": int(multipart_upload.max_parts) if multipart_upload is not None else 1,
    }


__all__ = ["create_upload_session"]
