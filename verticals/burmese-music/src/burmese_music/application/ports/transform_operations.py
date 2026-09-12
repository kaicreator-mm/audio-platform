from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol


class OperationRepository(Protocol):
    def get(self, operation_id: str) -> Mapping[str, object] | None: ...
    def add(
        self,
        operation: Mapping[str, object],
        inputs: Mapping[str, str],
        activity: Mapping[str, object] | None = None,
    ) -> Mapping[str, object]: ...
    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        song_id: str | None = None,
        operation_type: str | None = None,
    ) -> tuple[Sequence[Mapping[str, object]], str | None]: ...


__all__ = ["OperationRepository"]
