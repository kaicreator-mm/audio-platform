"""Safe newline-delimited job logs for the local worker."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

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


def redact(value: Any, *, key: str | None = None) -> Any:
    normalized = (key or "").lower().replace("-", "_")
    if any(marker in normalized for marker in _SENSITIVE):
        return "[REDACTED]"
    if isinstance(value, Mapping):
        return {str(item_key): redact(item, key=str(item_key)) for item_key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


class WorkerLogger:
    """Emit worker events without serialising payloads or credentials."""

    def __init__(
        self, name: str = "audio-platform-worker", *, environment: str = "development"
    ) -> None:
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
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": logging.getLevelName(level),
            "service": "audio-platform-worker",
            "environment": self._environment,
            "event": event,
            **{
                key: redact(value, key=key)
                for key, value in context.items()
                if key
                in {
                    "request_id",
                    "correlation_id",
                    "operator_id",
                    "job_id",
                    "operation_id",
                    "provider_request_id",
                }
                and value is not None
            },
            "details": redact(dict(details or {})),
        }
        self._logger.log(level, json.dumps(payload, sort_keys=True, separators=(",", ":")))


__all__ = ["WorkerLogger"]
