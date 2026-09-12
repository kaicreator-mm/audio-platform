from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol


class OperatorRepository(Protocol):
    def get(self, operator_id: str) -> Mapping[str, Any] | None: ...
    def add(self, operator: Mapping[str, Any]) -> Mapping[str, Any]: ...
    def save(self, operator: Mapping[str, Any], expected_revision: int) -> Mapping[str, Any]: ...
    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        role: str | None = None,
        disabled: bool | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...


__all__ = ["OperatorRepository"]
