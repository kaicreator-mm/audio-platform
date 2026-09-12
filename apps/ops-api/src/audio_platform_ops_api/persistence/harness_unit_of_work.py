"""Command-level unit of work for the Harness registry (P0-03).

Mirrors the platform's ``RepositoryUnitOfWork`` ownership model: entering the
boundary opens exactly one SQL connection and transaction and publishes a
context-local engine binding, so every store method called inside the boundary
shares the one connection without any process-shared object being mutated.
A concurrent request can never observe another request's transaction facade.
Nested units of work in the same context are rejected deterministically.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from .execution_context import reset_bound_engine, set_bound_engine
from .repositories import (
    HarnessAliasRepository,
    HarnessPackageRepository,
    HarnessSnapshotRepository,
    HarnessVersionRepository,
)


class NestedHarnessUnitOfWorkError(RuntimeError):
    """Raised when one command attempts to open a nested unit of work."""


_current: ContextVar[HarnessRegistryUnitOfWork | None] = ContextVar(
    "audio_platform_ops_api_harness_uow", default=None
)


class _BoundConnectionContext:
    """Context-manager facade that never commits or closes the bound conn."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    def __enter__(self) -> Any:
        return self._connection

    def __exit__(self, *_args: object) -> None:
        # The owning HarnessRegistryUnitOfWork handles commit/rollback/close.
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


class HarnessRegistryUnitOfWork:
    """Adapt the Harness registry store to the command-level UoW protocol."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._packages = HarnessPackageRepository(store)
        self._versions = HarnessVersionRepository(store)
        self._aliases = HarnessAliasRepository(store)
        self._snapshots = HarnessSnapshotRepository(store)
        self._token: object | None = None
        self._entered = False
        self._completed = False
        self._db_connection: Any | None = None
        self._db_transaction: Any | None = None
        self._engine_binding_token: Any | None = None

    @property
    def packages(self) -> HarnessPackageRepository:
        return self._packages

    @property
    def versions(self) -> HarnessVersionRepository:
        return self._versions

    @property
    def aliases(self) -> HarnessAliasRepository:
        return self._aliases

    @property
    def snapshots(self) -> HarnessSnapshotRepository:
        return self._snapshots

    def __enter__(self) -> HarnessRegistryUnitOfWork:
        if _current.get() is not None:
            raise NestedHarnessUnitOfWorkError("nested units of work are not supported")
        engine = getattr(self.store, "engine", None)
        connect = getattr(engine, "connect", None)
        if not callable(connect):
            raise RuntimeError("store does not expose an engine to bind")
        connection: Any = connect()
        try:
            transaction = connection.begin()
        except BaseException:
            connection.close()
            raise
        self._db_connection = connection
        self._db_transaction = transaction
        self._engine_binding_token = set_bound_engine(_BoundEngine(engine, connection))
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
        self._close_database_transaction()
        self._completed = True

    def rollback(self) -> None:
        if not self._entered:
            raise RuntimeError("unit of work is not active")
        if self._completed:
            return
        if self._db_transaction is not None:
            self._db_transaction.rollback()
        self._close_database_transaction()
        self._completed = True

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


__all__ = ["HarnessRegistryUnitOfWork", "NestedHarnessUnitOfWorkError"]
