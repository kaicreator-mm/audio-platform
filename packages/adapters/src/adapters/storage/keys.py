"""Deterministic content-addressed keys used by every object-store caller.

Keys are deliberately built in the adapter layer.  Application code passes a
content hash or an internally generated upload identifier, never a user
supplied path.  Keeping the builders small and strict prevents accidental
bucket/prefix drift between the API, worker, and cleanup tools.
"""

from __future__ import annotations

import re

from .base import InvalidObjectKey

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_UPLOAD_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,199}$")


def validate_content_hash(content_hash: str) -> str:
    """Return a lowercase SHA-256 hash or raise ``InvalidObjectKey``."""

    if not isinstance(content_hash, str) or _SHA256.fullmatch(content_hash) is None:
        raise InvalidObjectKey("content hash must be a lowercase 64-character sha256")
    return content_hash


def validate_upload_id(upload_id: str) -> str:
    """Validate the opaque, server-generated upload identifier."""

    if not isinstance(upload_id, str) or _UPLOAD_ID.fullmatch(upload_id) is None:
        raise InvalidObjectKey("upload id contains unsafe characters")
    return upload_id


def asset_key(content_hash: str) -> str:
    """Build the immutable key for a canonical/source audio object."""

    value = validate_content_hash(content_hash)
    return f"assets/sha256/{value[:2]}/{value}"


def artifact_key(content_hash: str) -> str:
    """Build the immutable key for a computed artifact payload."""

    value = validate_content_hash(content_hash)
    return f"artifacts/sha256/{value[:2]}/{value}"


def upload_key(upload_id: str, content_hash: str) -> str:
    """Build an isolated, short-lived ingestion key."""

    return f"uploads/{validate_upload_id(upload_id)}/{validate_content_hash(content_hash)}"


__all__ = [
    "asset_key",
    "artifact_key",
    "upload_key",
    "validate_content_hash",
    "validate_upload_id",
]
