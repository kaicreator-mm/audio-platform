from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


class EvalRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def create_run(
        self, run: Mapping[str, Any], objectives: Sequence[Mapping[str, Any]] = ()
    ) -> Mapping[str, Any]:
        values = dict(run)
        values["objectives"] = tuple(objectives)
        return self.store.create_eval_run(**values)

    def add_rating(self, rating: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.create_rating(**dict(rating))

    def close_run(self, run_id: str, expected_state: str = "open") -> Mapping[str, Any]:
        current = self.store.get_eval_run(run_id)
        if not current or current.get("state") != expected_state:
            raise RuntimeError("state_conflict")
        return self.store.close_eval_run(run_id)

    def get_evidence(self, run_id: str, **filters: Any) -> Mapping[str, Any] | None:
        return self.store.get_evidence(run_id, **filters)

    def list_evidence(self, **filters: Any) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        return self.store.list_evidence(**filters)


__all__ = ["EvalRepository"]
