from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol


class QcRepository(Protocol):
    def create_qc_result(self, **values: Any) -> Mapping[str, Any]: ...

    def get_qc_result(self, result_id: str) -> Mapping[str, Any] | None: ...

    def list_qc_results(
        self, *, version_id: str, limit: int, cursor: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...


__all__ = ["QcRepository"]
