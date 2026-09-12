from __future__ import annotations

from collections.abc import Mapping
from typing import Any, cast


class JobRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, job_id: str) -> Mapping[str, Any] | None:
        return self.store.get_job(job_id)

    def add(self, job: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.create_job(**dict(job))

    def transition(
        self,
        job_id: str,
        expected_state: str,
        next_state: str,
        patch: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        transition = getattr(self.store, "transition_job", None)
        if not callable(transition):
            raise RuntimeError("job transition adapter is unavailable")
        return cast(
            Mapping[str, Any],
            transition(
                job_id,
                expected_state=expected_state,
                next_state=next_state,
                patch=patch,
            ),
        )

    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        state: str | None = None,
        kind: str | None = None,
    ):
        return cast(
            Mapping[str, Any],
            self.store.list_jobs(limit=limit, cursor=after, state=state, kind=kind),
        )


__all__ = ["JobRepository"]
