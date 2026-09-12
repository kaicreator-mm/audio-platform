"""Idempotent bucket lifecycle helpers for S3-compatible object stores."""

from __future__ import annotations

import re
from typing import Any

_BUCKET = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")


def ensure_bucket(client: Any, bucket: str) -> str:
    """Return ``created`` or ``existing``; propagate auth/network failures."""

    if not isinstance(bucket, str) or not _BUCKET.fullmatch(bucket):
        raise ValueError(f"invalid bucket name: {bucket!r}")
    try:
        client.head_bucket(Bucket=bucket)
        return "existing"
    except Exception as exc:
        response = getattr(exc, "response", {})
        error = response.get("Error", {}) if isinstance(response, dict) else {}
        code = str(error.get("Code", "")) if isinstance(error, dict) else ""
        if code not in {"404", "NoSuchBucket", "NotFound"}:
            raise
    client.create_bucket(Bucket=bucket)
    return "created"


__all__ = ["ensure_bucket"]
