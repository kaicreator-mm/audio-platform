"""Explicit command-level unit of work.

Ownership model: a :class:`RepositoryUnitOfWork` opens exactly one SQL
connection and transaction when entered and publishes a *context-local* engine
binding for its transaction.  The shared repository's ``engine`` property
resolves to that binding while the unit of work is active, so every store and
repository method called inside the boundary shares the one connection without
any process-shared object being mutated; a concurrent request can never observe
another request's transaction facade.  In-memory stores keep their snapshot
rollback semantics.
"""

from __future__ import annotations

import copy
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from burmese_music.application.ports import UnitOfWork as UnitOfWorkProtocol

from .execution_context import reset_bound_engine, set_bound_engine
from .repositories import (
    ArtifactRepository,
    AssetRepository,
    AuditRepository,
    EvalRepository,
    JobRepository,
    OperationRepository,
    OperatorRepository,
    PerformanceOrderRepository,
    PerformerTaskRepository,
    QcRepository,
    SongRepository,
    UploadSessionRepository,
    VersionRepository,
)


class NestedUnitOfWorkError(RuntimeError):
    """Raised when one command attempts to open a nested unit of work."""


_current: ContextVar[RepositoryUnitOfWork | None] = ContextVar(
    "audio_platform_current_uow", default=None
)


class _BoundConnectionContext:
    """Context-manager facade that never commits or closes the bound conn."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    def __enter__(self) -> Any:
        return self._connection

    def __exit__(self, *_args: object) -> None:
        # The owning RepositoryUnitOfWork handles commit/rollback and close.
        return None


class _BoundEngine:
    """Route Engine connect/begin to one connection owned by this UoW."""

    def __init__(self, engine: Any, connection: Any) -> None:
        self._engine = engine
        self._connection = connection

    def connect(self) -> _BoundConnectionContext:
        return _BoundConnectionContext(self._connection)

    def begin(self) -> _BoundConnectionContext:
        return _BoundConnectionContext(self._connection)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._engine, name)


@dataclass
class RepositoryUnitOfWork(UnitOfWorkProtocol):
    """Adapt a repository store to the command-level UoW protocol."""

    store: Any
    _token: object | None = None
    _entered: bool = False
    _completed: bool = False
    _snapshot: dict[str, Any] | None = None
    _db_connection: Any | None = None
    _db_transaction: Any | None = None
    _engine_binding_token: Any | None = None

    def __post_init__(self) -> None:
        self._bind_repositories(self.store)

    def _bind_repositories(self, store: Any) -> None:
        self._songs = SongRepository(store)
        self._operators = OperatorRepository(store)
        self._assets = AssetRepository(store)
        self._versions = VersionRepository(store)
        self._operations = OperationRepository(store)
        self._artifacts = ArtifactRepository(store)
        self._jobs = JobRepository(store)
        self._audit = AuditRepository(store)
        self._evals = EvalRepository(store)
        self._uploads = UploadSessionRepository(store)
        self._qc = QcRepository(store)
        self._performer_tasks = PerformerTaskRepository(store)
        self._performance_orders = PerformanceOrderRepository(store)

    @property
    def songs(self) -> SongRepository:
        return self._songs

    @property
    def operators(self) -> OperatorRepository:
        return self._operators

    @property
    def assets(self) -> AssetRepository:
        return self._assets

    @property
    def versions(self) -> VersionRepository:
        return self._versions

    @property
    def operations(self) -> OperationRepository:
        return self._operations

    @property
    def artifacts(self) -> ArtifactRepository:
        return self._artifacts

    @property
    def jobs(self) -> JobRepository:
        return self._jobs

    @property
    def audit(self) -> AuditRepository:
        return self._audit

    @property
    def evals(self) -> EvalRepository:
        return self._evals

    @property
    def uploads(self) -> UploadSessionRepository:
        return self._uploads

    @property
    def qc(self) -> QcRepository:
        return self._qc

    @property
    def performer_tasks(self) -> PerformerTaskRepository:
        return self._performer_tasks

    @property
    def performance_orders(self) -> PerformanceOrderRepository:
        return self._performance_orders

    def __enter__(self) -> RepositoryUnitOfWork:
        if _current.get() is not None:
            raise NestedUnitOfWorkError("nested units of work are not supported")
        self._snapshot = self._take_snapshot()
        self._open_database_transaction()
        self._token = _current.set(self)
        self._entered = True
        self._completed = False
        return self

    def commit(self) -> None:
        if not self._entered:
            raise RuntimeError("unit of work is not active")
        if self._completed:
            raise RuntimeError("unit of work is already closed")
        if self._db_transaction is not None:
            self._db_transaction.commit()
        else:
            commit = getattr(self.store, "commit", None)
            if callable(commit):
                commit()
        self._close_database_transaction()
        self._snapshot = None
        self._completed = True

    def rollback(self) -> None:
        if not self._entered:
            raise RuntimeError("unit of work is not active")
        if self._completed:
            return
        if self._db_transaction is not None:
            self._db_transaction.rollback()
        else:
            rollback = getattr(self.store, "rollback", None)
            if callable(rollback):
                rollback()
            else:
                self._restore_snapshot()
        self._close_database_transaction()
        self._snapshot = None
        self._completed = True

    def _take_snapshot(self) -> dict[str, Any] | None:
        """Capture mutable in-memory repositories for real rollback semantics.

        SQLAlchemy-backed stores provide their own transaction methods.  The
        offline repository intentionally has no transaction dependency, so a
        deep copy of its row collections gives command tests the same atomic
        contract without copying locks or engines.
        """

        values = getattr(self.store, "__dict__", None)
        if not isinstance(values, dict) or callable(getattr(self.store, "commit", None)):
            return None
        snapshot: dict[str, Any] = {}
        for name, value in values.items():
            if name == "lock" or name.startswith("_"):
                continue
            try:
                snapshot[name] = copy.deepcopy(value)
            except (TypeError, ValueError):
                return None
        return snapshot

    def _restore_snapshot(self) -> None:
        if self._snapshot is None:
            return
        values = getattr(self.store, "__dict__", None)
        if not isinstance(values, dict):
            return
        lock = getattr(self.store, "lock", None)
        context: Any = lock if hasattr(lock, "__enter__") else _NullContext()
        with context:
            for name, value in self._snapshot.items():
                values[name] = copy.deepcopy(value)

    def _open_database_transaction(self) -> None:
        """Open one connection and publish the context-local binding."""

        engine = getattr(self.store, "engine", None)
        connect = getattr(engine, "connect", None)
        if not callable(connect):
            return
        connection: Any = connect()
        try:
            transaction = connection.begin()
        except BaseException:
            connection.close()
            raise
        self._db_connection = connection
        self._db_transaction = transaction
        self._engine_binding_token = set_bound_engine(_BoundEngine(engine, connection))

    def _close_database_transaction(self) -> None:
        if self._engine_binding_token is not None:
            reset_bound_engine(self._engine_binding_token)
            self._engine_binding_token = None
        connection = self._db_connection
        self._db_connection = None
        self._db_transaction = None
        if connection is not None:
            connection.close()

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        try:
            if exc_type is not None or not self._completed:
                self.rollback()
        finally:
            if self._db_transaction is not None:
                self._close_database_transaction()
            if self._token is not None:
                _current.reset(self._token)  # type: ignore[arg-type]
            self._entered = False


def unit_of_work(store: Any) -> RepositoryUnitOfWork:
    """Construct a new command boundary without opening a connection."""

    return RepositoryUnitOfWork(store)


class _NullContext:
    def __enter__(self) -> _NullContext:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


__all__ = ["NestedUnitOfWorkError", "RepositoryUnitOfWork", "unit_of_work"]
