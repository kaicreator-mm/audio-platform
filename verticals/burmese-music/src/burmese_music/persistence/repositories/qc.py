from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


class QcRepository:
    """Persistence adapter for explicit QC observations."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def create(self, values: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.create_qc_result(**dict(values))

    def get(self, result_id: str) -> Mapping[str, Any] | None:
        return self.store.get_qc_result(result_id)

    def list(
        self, *, version_id: str, limit: int, cursor: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        return self.store.list_qc_results(version_id=version_id, limit=limit, cursor=cursor)


__all__ = ["QcRepository"]
