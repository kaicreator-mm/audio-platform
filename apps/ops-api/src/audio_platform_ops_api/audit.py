"""Correlation and append-only audit helpers."""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from typing import Any

from fastapi import Request

_VISIBLE_ASCII = re.compile(r"^[\x20-\x7e]{1,128}$")


def correlation_id(request: Request) -> str:
    value = request.headers.get("X-Correlation-ID")
    if value is not None and _VISIBLE_ASCII.fullmatch(value):
        return value
    return uuid.uuid4().hex


def audit(
    request: Request,
    *,
    action: str,
    resource_type: str,
    resource_id: str,
    details: Mapping[str, Any] | None = None,
) -> None:
    identity = getattr(request.state, "identity", None)
    repository = request.app.state.container.repository
    add = getattr(repository, "add_audit", None)
    if callable(add):
        safe = {
            key: value
            for key, value in (details or {}).items()
            if key not in {"token", "authorization", "url", "secret"}
        }
        add(
            operator_id=getattr(identity, "operator_id", None),
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            correlation_id=getattr(request.state, "correlation_id", None),
            details=safe,
        )
