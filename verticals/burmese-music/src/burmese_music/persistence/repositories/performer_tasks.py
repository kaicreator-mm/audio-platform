from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


class PerformerTaskRepository:
    """Persistence adapter for rights-bound performer work items."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def create(self, values: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.create_performer_task(**dict(values))

    def get(self, task_id: str) -> Mapping[str, Any] | None:
        return self.store.get_performer_task(task_id)

    def list(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        state: str | None = None,
        performer_id: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]:
        return self.store.list_performer_tasks(
            limit=limit,
            cursor=cursor,
            song_id=song_id,
            state=state,
            performer_id=performer_id,
        )


__all__ = ["PerformerTaskRepository"]
