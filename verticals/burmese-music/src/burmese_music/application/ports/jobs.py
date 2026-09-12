from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol


class JobProgressSink(Protocol):
    """Ephemeral progress projection used by a worker adapter.

    The sink is deliberately narrower than the durable job repository.  A
    failure in this projection must never change the PostgreSQL job result.
    """

    def set(
        self,
        job_id: str,
        *,
        state: str,
        progress: int,
        heartbeat_at: str | None = None,
    ) -> None: ...

    def delete(self, job_id: str) -> None: ...


class JobRepository(Protocol):
    def get(self, job_id: str) -> Mapping[str, object] | None: ...
    def add(self, job: Mapping[str, object]) -> Mapping[str, object]: ...
    def transition(
        self,
        job_id: str,
        expected_state: str,
        next_state: str,
        patch: Mapping[str, object] | None = None,
    ) -> Mapping[str, object]: ...
    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        state: str | None = None,
        kind: str | None = None,
    ) -> tuple[Sequence[Mapping[str, object]], str | None]: ...


__all__ = ["JobProgressSink", "JobRepository"]
