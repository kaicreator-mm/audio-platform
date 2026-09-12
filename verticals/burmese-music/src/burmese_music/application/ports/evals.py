from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol


class EvalRepository(Protocol):
    def create_run(
        self, run: Mapping[str, object], objectives: Sequence[Mapping[str, object]] = ()
    ) -> Mapping[str, object]: ...
    def add_rating(self, rating: Mapping[str, object]) -> Mapping[str, object]: ...
    def close_run(self, run_id: str, expected_state: str = "open") -> Mapping[str, object]: ...
    def get_evidence(self, run_id: str, **filters: object) -> Mapping[str, object] | None: ...
    def list_evidence(
        self, **filters: object
    ) -> tuple[Sequence[Mapping[str, object]], str | None]: ...


__all__ = ["EvalRepository"]
