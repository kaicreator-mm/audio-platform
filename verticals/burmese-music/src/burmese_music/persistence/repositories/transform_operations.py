from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class OperationRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, operation_id: str) -> Mapping[str, Any] | None:
        return self.store.get_operation(operation_id)

    def add(
        self,
        operation: Mapping[str, Any],
        inputs: Mapping[str, str],
        activity: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        value = self.store.create_operation(
            operation_type=str(operation.get("type", "transform")),
            output_version_id=str(operation["output_version_id"]),
            input_version_ids_by_role=inputs,
            parameters=operation.get("parameters", {}),
            execution_record_id=operation.get("execution_record_id"),
            operation_id=str(operation["id"]) if operation.get("id") else None,
        )
        if activity:
            self.store.create_activity(**dict(activity))
        return value

    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        song_id: str | None = None,
        operation_type: str | None = None,
    ):
        return self.store.list_operations(
            limit=limit, cursor=after, song_id=song_id, operation_type=operation_type
        )


__all__ = ["OperationRepository"]
