"""Newline-delimited structured logging for the internal operations API."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

_SENSITIVE = frozenset(
    {
        "authorization",
        "cookie",
        "password",
        "secret",
        "token",
        "access_key",
        "secret_access_key",
        "query",
    }
)
_FIELDS = (
    "request_id",
    "correlation_id",
    "operator_id",
    "song_id",
    "version_id",
    "job_id",
    "operation_id",
    "provider_request_id",
)


def redact(value: Any, *, key: str | None = None) -> Any:
    """Recursively remove credential-bearing fields from a log payload."""

    normalized = (key or "").lower().replace("-", "_")
    if any(marker in normalized for marker in _SENSITIVE):
        return "[REDACTED]"
    if isinstance(value, Mapping):
        return {str(item_key): redact(item, key=str(item_key)) for item_key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    if isinstance(value, str) and ("?" in value or "#" in value):
        parsed = urlsplit(value)
        if parsed.scheme and parsed.netloc:
            return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    return value


class StructuredLogger:
    """Emit one safe JSON object per log record."""

    def __init__(self, name: str = "audio-platform", *, environment: str = "development") -> None:
        self._logger = logging.getLogger(name)
        self._environment = (environment or "development").lower()

    def emit(
        self,
        event: str,
        *,
        level: int = logging.INFO,
        details: Mapping[str, Any] | None = None,
        **context: Any,
    ) -> None:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": logging.getLevelName(level),
            "service": "audio-platform-ops-api",
            "environment": self._environment,
            "event": event,
        }
        for field in _FIELDS:
            value = context.get(field)
            if value is not None:
                payload[field] = redact(value, key=field)
        payload["details"] = redact(dict(details or {}))
        self._logger.log(level, json.dumps(payload, sort_keys=True, separators=(",", ":")))


def request_context(request: Any) -> dict[str, Any]:
    """Extract only the approved request correlation fields."""

    identity = getattr(getattr(request, "state", None), "identity", None)
    return {
        "request_id": getattr(getattr(request, "state", None), "correlation_id", None),
        "correlation_id": getattr(getattr(request, "state", None), "correlation_id", None),
        "operator_id": getattr(identity, "operator_id", None),
    }


__all__ = ["StructuredLogger", "redact", "request_context"]
