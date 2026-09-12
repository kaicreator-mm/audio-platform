"""Shared ingestion internals: upload helpers used by the carved handlers.

The upload state-machine helpers were previously private LibraryService
methods.  They are now module functions operating on the service object so the
handlers stay transport-neutral while the facade delegates to them.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..errors import ApplicationConflict

MAX_UPLOAD_SIZE = 2 * 1024 * 1024 * 1024


def cas_transition(fn: Callable[[], Any]) -> Any:
    """Translate a repository CAS rejection into an application conflict.

    Repositories enforce state transitions with one conditional UPDATE and
    raise ``RuntimeError("state_conflict")`` / ``RuntimeError("revision_conflict")``
    when zero rows matched.  Those outcomes must surface as a stable 409
    application conflict instead of an unclassified 500.
    """

    try:
        return fn()
    except RuntimeError as exc:
        if str(exc) in {"state_conflict", "revision_conflict"}:
            raise ApplicationConflict(
                "upload state transition was rejected", code=str(exc)
            ) from exc
        raise


def ensure_upload_active(
    service: Any, session: Mapping[str, Any], *, allow_completed: bool = False
) -> None:
    expires_at = session.get("expires_at")
    if isinstance(expires_at, str):
        try:
            expires = datetime.fromisoformat(expires_at)
        except ValueError as exc:
            raise ApplicationConflict("upload expiry metadata is invalid") from exc
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if expires <= datetime.now(UTC) and session.get("state") not in {
            "completed",
            "complete",
            "imported",
        }:
            try:
                service.repository.mark_upload_expired(session["id"])
            except RuntimeError as exc:
                if str(exc) != "state_conflict":
                    raise
                # A concurrent transition already moved the session out of
                # created/uploading; the caller treats it as not writable.
            raise ApplicationConflict("upload session has expired", code="state_conflict")
    allowed = {"created", "uploading"}
    if allow_completed:
        allowed.update({"completed", "complete"})
    if session.get("state") not in allowed:
        raise ApplicationConflict("upload session is not writable", code="state_conflict")


def ensure_upload_operator(session: Mapping[str, Any], operator_id: str | None) -> None:
    """Require the authenticated operator that created the upload session.

    The upload token is a capability, but it is deliberately not the only
    authorization check.  API callers must present both the token and the
    operator identity that is durably bound to the session.  Keeping this
    check in the application boundary also protects non-HTTP adapters from
    accidentally turning a leaked token into a cross-operator write.
    """

    owner = session.get("operator_id")
    if (
        not isinstance(owner, str)
        or not owner
        or not isinstance(operator_id, str)
        or not operator_id
        or not hmac.compare_digest(owner, operator_id)
    ):
        raise ApplicationConflict("upload belongs to another operator", code="forbidden")


def confined_upload_path(service: Any, session: Mapping[str, Any]) -> Path:
    """Resolve a persisted upload path and reject traversal outside data_dir."""

    candidate = Path(str(session["path"])).expanduser().resolve()
    try:
        candidate.relative_to(service.data_dir)
    except ValueError as exc:
        raise ApplicationConflict(
            "upload path is outside the configured data directory", code="forbidden"
        ) from exc
    return candidate


def restore_multipart_upload_state(
    service: Any, session: Mapping[str, Any], provider_multipart_upload_id: str
) -> None:
    """Rehydrate adapter state from the PostgreSQL-owned upload row.

    The provider upload itself remains durable; this call only restores the
    adapter's in-process validation context after an API restart.
    """

    from adapters.storage import CapabilityUnavailable as ObjectCapabilityUnavailable

    restore = getattr(service.object_store, "restore_multipart", None)
    if not callable(restore):
        return
    try:
        restore(
            provider_multipart_upload_id,
            bucket=str(session.get("bucket") or "reference-ingestion"),
            key=str(session["object_key"]),
            content_hash=str(session["content_hash"]),
            size_bytes=int(session["size_bytes"]),
            media_type=str(session["media_type"]),
            expires_at=(
                str(session["expires_at"]) if session.get("expires_at") is not None else None
            ),
        )
    except ObjectCapabilityUnavailable as exc:
        from ..errors import CapabilityUnavailable

        raise CapabilityUnavailable("multipart upload provider session is unavailable") from exc


def upload_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


__all__ = [
    "MAX_UPLOAD_SIZE",
    "cas_transition",
    "confined_upload_path",
    "ensure_upload_active",
    "ensure_upload_operator",
    "restore_multipart_upload_state",
    "upload_token_hash",
]
