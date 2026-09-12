"""Shared mapping-field access for the scoped Harness repositories."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _require(values: Mapping[str, Any], key: str) -> Any:
    try:
        return values[key]
    except KeyError:
        raise KeyError(f"harness record is missing required field {key!r}") from None


__all__ = ["_require"]
