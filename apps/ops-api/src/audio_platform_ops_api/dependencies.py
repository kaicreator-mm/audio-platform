"""Composition root and request-independent dependency container."""

from __future__ import annotations

import re
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from adapters.storage import (
    build_object_store as build_configured_object_store,
)
from adapters.storage import (
    create_boto3_client,
)
from burmese_music.application import LibraryService
from burmese_music.persistence import InMemoryLibraryRepository, SqlAlchemyLibraryRepository
from pydantic import SecretStr
from sqlalchemy import text

from .application.harness import HarnessRegistryService
from .persistence import HarnessRegistryStore
from .security import TokenVerifier
from .settings import Settings


@dataclass
class AppContainer:
    settings: Settings
    repository: Any
    service: LibraryService
    verifier: TokenVerifier
    harness: HarnessRegistryService
    executor: ThreadPoolExecutor = field(
        default_factory=lambda: ThreadPoolExecutor(
            max_workers=4, thread_name_prefix="audio-platform"
        )
    )
    futures: set[Future[Any]] = field(default_factory=set)
    _started: bool = field(default=False, init=False, repr=False)

    def submit(self, fn: Any, *args: Any, **kwargs: Any) -> Future[Any]:
        future = self.executor.submit(fn, *args, **kwargs)
        self.futures.add(future)
        future.add_done_callback(self.futures.discard)
        return future

    def startup(self) -> None:
        # Schema ownership belongs exclusively to Alembic.  Application
        # startup must never create or mutate tables behind the migration
        # runner's back; deployment runs ``alembic upgrade head`` first.
        if self._started:
            return
        self.repository.seed_operator()
        # SQLite + local files are a complete supported runtime. Optional
        # external backends are probed only when explicitly requested.
        if self.settings.probe_external_services:
            health = self.health()
            if health["status"] != "ready":
                raise RuntimeError("configured external dependencies are not ready")
        # The jobs table is the durable queue. Re-submit committed created/queued
        # rows after restart; claim CAS keeps API and an optional DB worker safe.
        from .jobs import recover_pending

        recover_pending(self)
        self._started = True

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=False)
        close = getattr(self.repository, "close", None)
        if callable(close):
            close()
        harness_engine = getattr(self.harness.store, "engine", None)
        dispose = getattr(harness_engine, "dispose", None)
        if callable(dispose):
            dispose()
        self._started = False

    def health(self) -> dict[str, Any]:
        database = "ready"
        engine = getattr(self.repository, "engine", None)
        if engine is not None:
            try:
                with engine.connect() as db_connection:
                    db_connection.execute(text("SELECT 1"))
            except Exception:
                database = "unavailable"
        object_storage = self.service.object_storage_health()
        worker = "ready" if not self.executor._shutdown else "unavailable"
        required_dependencies = [database, worker]
        # Local filesystem storage reports ready and is part of the default
        # standalone profile. An explicitly configured remote store participates
        # in readiness when external probes are requested.
        if object_storage != "unknown":
            required_dependencies.append(object_storage)
        state = "ready" if all(value == "ready" for value in required_dependencies) else "degraded"
        return {
            "status": state,
            "dependencies": {
                "database": database,
                "object_storage": object_storage,
                "worker": worker,
            },
        }

    # The worker treats a running job whose heartbeat is older than this as
    # stale; keep the metrics cutoff aligned with the durable recovery policy.
    # keep the metrics cutoff aligned with that durable signal.
    _STALE_JOB_LEASE_SECONDS = 1200

    def metrics(self) -> dict[str, Any]:
        """Operational counters derived from durable state, never credentials.

        Job counters come from the migrated jobs table (PostgreSQL or a real
        SQLite dev database).  An in-memory test repository has no durable
        table and reports ``jobs: None`` rather than a fabricated zero queue.
        """
        return {
            "revision": self._revision(),
            "jobs": self._job_metrics(),
        }

    def _revision(self) -> dict[str, str | None]:
        return {
            "service": self.settings.service_version,
            "schema_revision": self._schema_revision(),
            "build": self._web_build_revision(),
        }

    def _schema_revision(self) -> str | None:
        engine = getattr(self.repository, "engine", None)
        if engine is None:
            return None
        try:
            with engine.connect() as connection:
                row = connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one_or_none()
        except Exception:
            return None
        return str(row) if row else None

    def _web_build_revision(self) -> str | None:
        # The hashed entry bundle name in index.html identifies the served
        # build; absent the web profile there is nothing to report.
        dist = self.settings.web_dist_dir
        if dist is None:
            return None
        try:
            match = re.search(
                r"/assets/([A-Za-z0-9_.-]+)", (dist / "index.html").read_text(encoding="utf-8")
            )
        except OSError:
            return None
        return match.group(1) if match else None

    def _job_metrics(self) -> dict[str, int] | None:
        engine = getattr(self.repository, "engine", None)
        if engine is None:
            return None
        cutoff = self._stale_cutoff()
        try:
            with engine.connect() as connection:
                counts = {
                    state: int(count)
                    for state, count in connection.execute(
                        text("SELECT state, COUNT(*) FROM jobs GROUP BY state")
                    )
                }
                totals = connection.execute(
                    text(
                        "SELECT"
                        "  COALESCE(SUM(attempt_count), 0),"
                        "  COALESCE(SUM(CASE WHEN state = 'queued' AND attempt_count > 0"
                        "    THEN 1 ELSE 0 END), 0),"
                        "  COALESCE(SUM(CASE WHEN state = 'running'"
                        "    AND heartbeat_at IS NOT NULL AND heartbeat_at <= :cutoff"
                        "    THEN 1 ELSE 0 END), 0)"
                        " FROM jobs"
                    ),
                    {"cutoff": cutoff},
                ).one()
        except Exception:
            # The schema may not be migrated yet; a missing table is real
            # operational information, not a zero backlog.
            return None
        return {
            state: counts.get(state, 0)
            for state in ("created", "queued", "running", "succeeded", "failed", "cancelled")
        } | {
            "attempts_total": int(totals[0] or 0),
            "retries_inflight": int(totals[1] or 0),
            "stale_running": int(totals[2] or 0),
        }

    def _stale_cutoff(self) -> str:
        return (datetime.now(UTC) - timedelta(seconds=self._STALE_JOB_LEASE_SECONDS)).isoformat()


def build_container(settings: Settings, repository: Any | None = None) -> AppContainer:
    settings = settings.prepare()
    if repository is None:
        repository = SqlAlchemyLibraryRepository(settings.database_url)
    object_store = build_object_store(settings)
    service = LibraryService(
        repository,
        data_dir=settings.data_dir,
        source_root=settings.music_root,
        human_gates_enabled=settings.human_gates_enabled,
        object_store=object_store,
    )
    verifier = TokenVerifier(
        repository,
        hashes_file=settings.operator_token_hashes_file,
        dev_token=(settings.dev_token.get_secret_value() if settings.dev_token else None),
    )
    # The Harness registry store owns the harness_* tables in the same
    # database (Alembic migrations 0019/0020); only this composition root
    # names the concrete store (architecture gate).
    harness_store = HarnessRegistryStore(settings.database_url)
    harness = HarnessRegistryService(harness_store)
    return AppContainer(
        settings=settings,
        repository=repository,
        service=service,
        verifier=verifier,
        harness=harness,
    )


def build_object_store(settings: Settings) -> Any:
    """Construct the configured object store without connecting at import time.

    Development/test settings keep the deterministic local backend. When an
    S3 endpoint is configured, the composition root creates a boto3 client and
    maps the service's logical collections to the operator-selected physical
    bucket names. The first network call still occurs only from startup or a
    request/worker operation.
    """

    return build_configured_object_store(
        data_dir=settings.data_dir,
        endpoint_url=settings.s3_endpoint_url,
        region=settings.s3_region,
        access_key_id=(
            settings.s3_access_key_id.get_secret_value() if settings.s3_access_key_id else None
        ),
        secret_access_key=(
            settings.s3_secret_access_key.get_secret_value()
            if settings.s3_secret_access_key
            else None
        ),
        ingestion_bucket=settings.s3_ingestion_bucket,
        asset_bucket=settings.s3_asset_bucket,
        artifact_bucket=settings.s3_artifact_bucket,
        training_bucket=settings.s3_training_bucket,
        addressing_style=settings.s3_addressing_style,
        client_factory=create_boto3_client,
    )


def build_test_container(settings: Settings | None = None) -> AppContainer:
    selected = settings or Settings(database_url="sqlite://", dev_token=SecretStr("t" * 32))
    return build_container(selected, InMemoryLibraryRepository())
