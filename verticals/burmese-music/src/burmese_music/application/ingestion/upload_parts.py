"""Upload/record-part ingestion handlers (single-shot and multipart parts)."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import AsyncIterable, Mapping
from typing import Any

from adapters.storage import CapabilityUnavailable as ObjectCapabilityUnavailable
from adapters.storage import MultipartPart

from ..errors import ApplicationConflict, CapabilityUnavailable, NotFound
from ._common import (
    cas_transition,
    confined_upload_path,
    ensure_upload_active,
    ensure_upload_operator,
    restore_multipart_upload_state,
    upload_token_hash,
)


def _session(service: Any, upload_id: str) -> Mapping[str, Any]:
    session = service.repository.get_upload_session(upload_id)
    if session is None:
        raise NotFound("upload session was not found")
    return session


def _matches_token(session: Mapping[str, Any], token: str) -> bool:
    return hmac.compare_digest(str(session["token_hash"]), upload_token_hash(token))


def write_upload(
    service: Any,
    upload_id: str,
    body: bytes,
    token: str,
    *,
    operator_id: str | None = None,
    correlation_id: str | None = None,
) -> Mapping[str, Any]:
    session = _session(service, upload_id)
    if not _matches_token(session, token):
        raise ApplicationConflict("upload capability is invalid", code="forbidden")
    ensure_upload_active(service, session)
    ensure_upload_operator(session, operator_id)
    if session.get("multipart"):
        raise ApplicationConflict(
            "multipart sessions require uploading individual parts", code="state_conflict"
        )
    if len(body) != session["size_bytes"]:
        raise ApplicationConflict(
            "uploaded size does not match the session", code="content_conflict"
        )
    path = confined_upload_path(service, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    observed = hashlib.sha256(body).hexdigest()
    if observed != session["content_hash"]:
        path.unlink(missing_ok=True)
        raise ApplicationConflict(
            "uploaded content hash does not match the session", code="content_conflict"
        )
    object_key = str(session.get("object_key") or f"uploads/{upload_id}/{observed}")
    object_uri = service.object_store.put(
        "reference-ingestion",
        object_key,
        body,
        media_type=session["media_type"],
    )
    service._run_db_with_audit(
        lambda: cas_transition(lambda: service.repository.mark_upload_complete(upload_id, [])),
        operator_id=operator_id or str(session.get("operator_id") or "") or None,
        action="asset.upload.complete",
        resource_type="upload_session",
        resource_id=upload_id,
        correlation_id=correlation_id,
        details={"content_hash": observed, "size_bytes": len(body)},
    )
    return {
        "upload_id": upload_id,
        "state": "completed",
        "content_hash": observed,
        "object_uri": object_uri,
    }


async def write_upload_stream(
    service: Any,
    upload_id: str,
    chunks: AsyncIterable[bytes],
    token: str,
    *,
    operator_id: str | None = None,
    correlation_id: str | None = None,
) -> Mapping[str, Any]:
    """Consume a raw HTTP body incrementally and complete a single upload.

    This keeps large request bodies on disk while preserving the exact
    size/hash checks of :func:`write_upload`.  Multipart sessions continue to
    use their per-part protocol and never enter this path.
    """

    session = _session(service, upload_id)
    if not _matches_token(session, token):
        raise ApplicationConflict("upload capability is invalid", code="forbidden")
    ensure_upload_active(service, session)
    ensure_upload_operator(session, operator_id)
    if session.get("multipart"):
        raise ApplicationConflict(
            "multipart sessions require uploading individual parts", code="state_conflict"
        )
    path = confined_upload_path(service, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("wb") as handle:
            async for chunk in chunks:
                if not isinstance(chunk, bytes):
                    raise ApplicationConflict("uploaded body is invalid", code="content_conflict")
                size += len(chunk)
                if size > int(session["size_bytes"]):
                    raise ApplicationConflict(
                        "uploaded size does not match the session", code="content_conflict"
                    )
                digest.update(chunk)
                handle.write(chunk)
        if size != int(session["size_bytes"]):
            raise ApplicationConflict(
                "uploaded size does not match the session", code="content_conflict"
            )
        observed = digest.hexdigest()
        if observed != session["content_hash"]:
            raise ApplicationConflict(
                "uploaded content hash does not match the session", code="content_conflict"
            )
        object_key = str(session.get("object_key") or f"uploads/{upload_id}/{observed}")
        put_file = getattr(service.object_store, "put_file", None)
        if callable(put_file):
            object_uri = put_file(
                "reference-ingestion", object_key, path, media_type=session["media_type"]
            )
        else:
            object_uri = service.object_store.put(
                "reference-ingestion",
                object_key,
                path.read_bytes(),
                media_type=session["media_type"],
            )
    except ApplicationConflict:
        path.unlink(missing_ok=True)
        raise
    except Exception:
        path.unlink(missing_ok=True)
        raise
    service._run_db_with_audit(
        lambda: cas_transition(lambda: service.repository.mark_upload_complete(upload_id, [])),
        operator_id=operator_id or str(session.get("operator_id") or "") or None,
        action="asset.upload.complete",
        resource_type="upload_session",
        resource_id=upload_id,
        correlation_id=correlation_id,
        details={"content_hash": observed, "size_bytes": size},
    )
    return {
        "upload_id": upload_id,
        "state": "completed",
        "content_hash": observed,
        "object_uri": object_uri,
    }


def write_upload_part(
    service: Any,
    upload_id: str,
    part_number: int,
    body: bytes,
    token: str,
    *,
    operator_id: str | None = None,
    correlation_id: str | None = None,
) -> Mapping[str, Any]:
    """Accept a fully materialized multipart part (non-streaming callers).

    S3 deployments normally use the presigned request returned by session
    creation; this endpoint exists only as a bounded fallback when the
    configured adapter has no presign capability.  HTTP callers must use
    :func:`write_upload_part_stream` so the part limit is enforced while the
    body is still on the wire.
    """
    session = _session(service, upload_id)
    return _upload_part(
        service,
        session,
        part_number,
        body,
        token,
        operator_id=operator_id,
        correlation_id=correlation_id,
    )


async def write_upload_part_stream(
    service: Any,
    upload_id: str,
    part_number: int,
    chunks: AsyncIterable[bytes],
    token: str,
    *,
    operator_id: str | None = None,
    correlation_id: str | None = None,
) -> Mapping[str, Any]:
    """Consume a multipart part incrementally with a hard byte limit.

    The part is rejected as soon as the accumulated size exceeds the adapter's
    part size, so an oversized body is never materialized in process memory.  A
    client disconnect or stream error aborts the read without persisting any
    durable part record.
    """
    session = _session(service, upload_id)

    from adapters.storage.s3 import PART_SIZE

    buffer = bytearray()
    try:
        async for chunk in chunks:
            if not isinstance(chunk, bytes):
                raise ApplicationConflict("multipart part is invalid", code="content_conflict")
            buffer.extend(chunk)
            if len(buffer) > PART_SIZE:
                raise ApplicationConflict(
                    "multipart part exceeds the supported part size",
                    code="content_conflict",
                )
    except ApplicationConflict:
        raise
    except Exception:
        # A stream/disconnect failure must not leave a durable part row.
        raise ApplicationConflict(
            "multipart part could not be read", code="content_conflict"
        ) from None
    return _upload_part(
        service,
        session,
        part_number,
        bytes(buffer),
        token,
        operator_id=operator_id,
        correlation_id=correlation_id,
    )


def _upload_part(
    service: Any,
    session: Mapping[str, Any],
    part_number: int,
    body: bytes,
    token: str,
    *,
    operator_id: str | None = None,
    correlation_id: str | None = None,
) -> Mapping[str, Any]:
    """Validate and durably record one bounded multipart part."""
    upload_id = str(session["id"])
    if not session.get("multipart"):
        raise ApplicationConflict("upload session is not multipart", code="state_conflict")
    if not _matches_token(session, token):
        raise ApplicationConflict("upload capability is invalid", code="forbidden")
    ensure_upload_active(service, session)
    ensure_upload_operator(session, operator_id)
    provider_multipart_upload_id = session.get("multipart_upload_id")
    if not isinstance(provider_multipart_upload_id, str) or not provider_multipart_upload_id:
        raise CapabilityUnavailable("multipart upload provider session is unavailable")
    restore_multipart_upload_state(service, session, provider_multipart_upload_id)
    upload_part = getattr(service.object_store, "upload_part", None)
    if not callable(upload_part):
        raise CapabilityUnavailable("multipart part upload is unavailable")
    try:
        part = upload_part(provider_multipart_upload_id, part_number, body)
    except ObjectCapabilityUnavailable as exc:
        raise CapabilityUnavailable("multipart part upload is unavailable") from exc
    if not isinstance(part, MultipartPart):
        raise CapabilityUnavailable("multipart part upload returned invalid metadata")
    value = {
        "part_number": int(part.part_number),
        "etag": str(part.etag),
        "size_bytes": int(part.size_bytes),
    }
    service._run_db_with_audit(
        lambda: cas_transition(lambda: service.repository.record_upload_part(upload_id, value)),
        operator_id=operator_id or str(session.get("operator_id") or "") or None,
        action="asset.upload.part",
        resource_type="upload_session",
        resource_id=upload_id,
        correlation_id=correlation_id,
        details={"part_number": int(part.part_number), "size_bytes": int(part.size_bytes)},
    )
    return {"upload_id": upload_id, **value, "state": "uploading"}


__all__ = [
    "write_upload",
    "write_upload_part",
    "write_upload_part_stream",
    "write_upload_stream",
]
