"""Ports used by the internal application service.

The port deliberately deals in plain mappings. Persistence and transport
schemas are adapters at the edge; the music service does not know about
SQLAlchemy sessions or Pydantic models.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Protocol


class RepositoryPort(Protocol):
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

    def get_version(self, version_id: str) -> Mapping[str, Any] | None: ...

    def get_asset(self, asset_id: str) -> Mapping[str, Any] | None: ...

    def create_job(
        self, kind: str, queue: str, payload: Mapping[str, Any], **values: Any
    ) -> Mapping[str, Any]: ...

    def get_job(self, job_id: str) -> Mapping[str, Any] | None: ...

    def update_job(self, job_id: str, **values: Any) -> Mapping[str, Any]: ...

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

    def list_operations(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        operation_type: str | None = None,
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def get_operation(self, operation_id: str) -> Mapping[str, Any] | None: ...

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

    def list_activities(
        self, *, limit: int, cursor: str | None = None, song_id: str
    ) -> tuple[Sequence[Mapping[str, Any]], str | None]: ...

    def get_activity(self, activity_id: str) -> Mapping[str, Any] | None: ...
