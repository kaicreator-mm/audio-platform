from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import update


class OperatorRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, operator_id: str) -> Mapping[str, Any] | None:
        return self.store.get_operator(operator_id)

    def add(self, operator: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.seed_operator(
            operator_id=str(operator["id"]),
            handle=str(operator.get("handle", operator["id"])),
            role=str(operator.get("role", "viewer")),
        )

    def save(self, operator: Mapping[str, Any], expected_revision: int) -> Mapping[str, Any]:
        current = self.get(str(operator["id"]))
        if current is None:
            raise KeyError(operator["id"])
        if int(current.get("revision", 0)) != expected_revision:
            raise RuntimeError("revision_conflict")
        if not hasattr(self.store, "engine"):
            values = {
                key: operator[key]
                for key in ("handle", "display_name", "role", "disabled")
                if key in operator
            }
            with getattr(self.store, "lock", _NullContext()):
                row = self.store.operators[str(operator["id"])]
                row.update(values)
                row["revision"] = expected_revision + 1
                row["updated_at"] = datetime.now(UTC).isoformat()
                return row
        values = {
            key: operator[key]
            for key in ("handle", "display_name", "role", "disabled")
            if key in operator
        }
        values.update(revision=expected_revision + 1)
        with self.store.engine.begin() as conn:
            result = conn.execute(
                update(self.store.operators)
                .where(
                    self.store.operators.c.id == str(operator["id"]),
                    self.store.operators.c.revision == expected_revision,
                )
                .values(**values)
            )
            if result.rowcount != 1:
                raise RuntimeError("revision_conflict")
        return self.get(str(operator["id"])) or {}

    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        role: str | None = None,
        disabled: bool | None = None,
    ):
        return self.store.list_operators(limit=limit, cursor=after, role=role, disabled=disabled)


__all__ = ["OperatorRepository"]


class _NullContext:
    def __enter__(self) -> _NullContext:
        return self

    def __exit__(self, *_args: object) -> None:
        return None
