"""Transport-neutral application and persistence protocols.

The protocols use immutable plain mappings at the application boundary. They
do not import SQLAlchemy, FastAPI, Redis/RQ, or an S3 SDK; those concerns
belong to concrete adapters in the composition roots.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from .jobs import JobProgressSink


@dataclass(frozen=True, slots=True)
class Page:
    """Stable page value shared by all query ports."""

    items: tuple[Mapping[str, Any], ...]
    next_cursor: str | None = None


class RepositoryPort(Protocol):
    """Compatibility aggregate used by the existing LibraryService."""

    def create_song(self, title: str, operator_id: str, **values: Any) -> Mapping[str, Any]: ...

    def get_song(self, song_id: str) -> Mapping[str, Any] | None: ...

    def list_songs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        query: str | None = None,
        status: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def get_asset(self, asset_id: str) -> Mapping[str, Any] | None: ...

    def get_version(self, version_id: str) -> Mapping[str, Any] | None: ...

    def get_job(self, job_id: str) -> Mapping[str, Any] | None: ...

    def update_job(self, job_id: str, **values: Any) -> Mapping[str, Any]: ...

    def create_job(
        self, kind: str, queue: str, payload: Mapping[str, Any], **values: Any
    ) -> Mapping[str, Any]: ...

    def create_asset(self, **values: Any) -> Mapping[str, Any]: ...

    def create_version(self, **values: Any) -> Mapping[str, Any]: ...

    def create_operation(
        self,
        *,
        operation_type: str,
        output_version_id: str,
        input_version_ids_by_role: Mapping[str, str],
        parameters: Mapping[str, Any] | None = None,
        execution_record_id: str | None = None,
        operation_id: str | None = None,
    ) -> Mapping[str, Any]: ...

    def get_operation(self, operation_id: str) -> Mapping[str, Any] | None: ...

    def list_operations(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        operation_type: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def create_activity(
        self,
        *,
        song_id: str,
        kind: str,
        details: Mapping[str, Any] | None = None,
        actor_id: str | None = None,
        operation_id: str | None = None,
        activity_id: str | None = None,
    ) -> Mapping[str, Any]: ...

    def get_activity(self, activity_id: str) -> Mapping[str, Any] | None: ...

    def list_activities(
        self, *, limit: int, cursor: str | None = None, song_id: str
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def select_version(
        self, song_id: str, version_id: str, *, expected_revision: int
    ) -> Mapping[str, Any]: ...

    def finalize_version(self, version_id: str) -> Mapping[str, Any]: ...

    def create_analysis_artifact(
        self,
        version_id: str,
        result: Mapping[str, Any],
        operator_id: str,
        *,
        payload_uri: str | None = None,
        payload_hash: str | None = None,
    ) -> Mapping[str, Any]: ...

    def list_analysis_artifacts_for_asset(
        self, asset_id: str, *, limit: int = 100
    ) -> Sequence[Mapping[str, Any]]: ...

    def create_eval_run(self, **values: Any) -> Mapping[str, Any]: ...

    def get_eval_run(self, run_id: str) -> Mapping[str, Any] | None: ...

    def list_eval_runs(
        self, *, limit: int, cursor: str | None = None, state: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def close_eval_run(self, run_id: str) -> Mapping[str, Any]: ...

    def create_rating(self, **values: Any) -> Mapping[str, Any]: ...

    def create_qc_result(self, **values: Any) -> Mapping[str, Any]: ...

    def get_qc_result(self, result_id: str) -> Mapping[str, Any] | None: ...

    def list_qc_results(
        self, *, version_id: str, limit: int, cursor: str | None = None
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def create_performer_task(self, **values: Any) -> Mapping[str, Any]: ...

    def get_performer_task(self, task_id: str) -> Mapping[str, Any] | None: ...

    def list_performer_tasks(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        state: str | None = None,
        performer_id: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def create_performance_order(self, **values: Any) -> Mapping[str, Any]: ...

    def get_performance_order(self, order_id: str) -> Mapping[str, Any] | None: ...

    def list_performance_orders(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        version_id: str | None = None,
        state: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def transition_performance_order(
        self, order_id: str, next_state: str, *, expected_revision: int
    ) -> Mapping[str, Any]: ...

    def get_evidence(self, run_id: str, **filters: Any) -> Mapping[str, Any] | None: ...

    def list_evidence(self, **filters: Any) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def get_benchmark(self, profile_id: str) -> Mapping[str, Any] | None: ...

    def list_benchmarks(self, **filters: Any) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def list_operators(self, **filters: Any) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def get_operator(self, operator_id: str) -> Mapping[str, Any] | None: ...

    def add_audit(self, **values: Any) -> Mapping[str, Any] | None: ...

    def list_object_references(self) -> Sequence[str]: ...


class ReadRepository(RepositoryPort, Protocol):
    """Read-only subset used by query commands."""


class UnitOfWork(Protocol):
    """One outer transaction owned by an application command."""

    @property
    def songs(self) -> Any: ...

    @property
    def assets(self) -> Any: ...

    @property
    def versions(self) -> Any: ...

    @property
    def operations(self) -> Any: ...

    @property
    def artifacts(self) -> Any: ...

    @property
    def jobs(self) -> Any: ...

    @property
    def audit(self) -> Any: ...

    @property
    def evals(self) -> Any: ...

    @property
    def qc(self) -> Any: ...

    @property
    def performer_tasks(self) -> Any: ...

    @property
    def performance_orders(self) -> Any: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def __enter__(self) -> UnitOfWork: ...

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None: ...


__all__ = ["JobProgressSink", "Page", "ReadRepository", "RepositoryPort", "UnitOfWork"]
