from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol


class AuditRepository(Protocol):
    def append(self, event: Mapping[str, object]) -> Mapping[str, object]: ...


__all__ = ["AuditRepository"]
