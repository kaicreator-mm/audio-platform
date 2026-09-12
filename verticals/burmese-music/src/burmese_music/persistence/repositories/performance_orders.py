from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


class PerformanceOrderRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def create(self, values: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.create_performance_order(**dict(values))

    def get(self, order_id: str) -> Mapping[str, Any] | None:
        return self.store.get_performance_order(order_id)

    def list(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        version_id: str | None = None,
        state: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        return self.store.list_performance_orders(
            limit=limit, cursor=cursor, version_id=version_id, state=state
        )

    def transition(
        self, order_id: str, next_state: str, *, expected_revision: int
    ) -> Mapping[str, Any]:
        return self.store.transition_performance_order(
            order_id, next_state, expected_revision=expected_revision
        )


__all__ = ["PerformanceOrderRepository"]
