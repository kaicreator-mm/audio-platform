"""Bounded, read-only optional dependency health probes."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

HealthStatus = Literal["ready", "unavailable", "unauthorized", "unknown"]


@dataclass(frozen=True, slots=True)
class HealthResult:
    dependency: str
    status: HealthStatus
    detail: str = ""
    observed_at: str = ""

    def __post_init__(self) -> None:
        if not self.observed_at:
            object.__setattr__(self, "observed_at", datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, str]:
        return {
            "dependency": self.dependency,
            "status": self.status,
            "detail": self.detail,
            "observed_at": self.observed_at,
        }


def probe_database(database_url: str) -> HealthResult:
    try:
        from sqlalchemy import create_engine, text

        engine = create_engine(database_url, pool_pre_ping=True)
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        finally:
            engine.dispose()
    except Exception as exc:
        return HealthResult("database", "unavailable", _safe_exception(exc))
    return HealthResult("database", "ready", "SELECT 1 succeeded")


def probe_postgres(database_url: str, *, connect: Callable[[], Any] | None = None) -> HealthResult:
    if connect is not None:
        try:
            connection = connect()
            try:
                execute = getattr(connection, "execute", None)
                if callable(execute):
                    execute("SELECT 1")
            finally:
                close = getattr(connection, "close", None)
                if callable(close):
                    close()
        except Exception as exc:
            return HealthResult("postgres", "unavailable", _safe_exception(exc))
        return HealthResult("postgres", "ready", "SELECT 1 succeeded")
    result = probe_database(database_url)
    return HealthResult("postgres", result.status, result.detail, result.observed_at)


def probe_s3(
    endpoint_url: str,
    bucket: str,
    *,
    access_key_id: str | None = None,
    secret_access_key: str | None = None,
    client: Any | None = None,
    client_factory: Callable[[str], Any] | None = None,
) -> HealthResult:
    selected = client
    try:
        if selected is None:
            if client_factory is not None:
                selected = client_factory(endpoint_url)
            else:
                from adapters.storage.boto3_client import create_boto3_client

                if not access_key_id or not secret_access_key:
                    return HealthResult("s3", "unknown", "credentials were not supplied")
                selected = create_boto3_client(
                    endpoint_url=endpoint_url,
                    region="us-east-1",
                    access_key_id=access_key_id,
                    secret_access_key=secret_access_key,
                )
        head = getattr(selected, "head_bucket", None)
        if callable(head):
            head(Bucket=bucket)
        else:
            listing = getattr(selected, "list_objects_v2", None)
            if not callable(listing):
                return HealthResult("s3", "unknown", "client has no metadata-only bucket probe")
            listing(Bucket=bucket, MaxKeys=1)
    except Exception as exc:
        return HealthResult(
            "s3", "unauthorized" if _is_unauthorized(exc) else "unavailable", _safe_exception(exc)
        )
    return HealthResult("s3", "ready", "bucket metadata probe succeeded")


def _is_unauthorized(exc: Exception) -> bool:
    response = getattr(exc, "response", None)
    if isinstance(response, Mapping):
        metadata = response.get("ResponseMetadata")
        if isinstance(metadata, Mapping) and metadata.get("HTTPStatusCode") in {401, 403}:
            return True
    return getattr(exc, "status_code", None) in {401, 403}


def _safe_exception(exc: Exception) -> str:
    text = str(exc).replace("\r", " ").replace("\n", " ")
    return (text[:157] + "...") if len(text) > 160 else (text or exc.__class__.__name__)


__all__ = ["HealthResult", "HealthStatus", "probe_database", "probe_postgres", "probe_s3"]
