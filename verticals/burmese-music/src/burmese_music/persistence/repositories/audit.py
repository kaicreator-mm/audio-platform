from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class AuditRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def append(self, event: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.add_audit(**dict(event))


__all__ = ["AuditRepository"]
