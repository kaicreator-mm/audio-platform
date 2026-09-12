"""Thread-safe in-memory Harness registry (the framework-neutral adapter).

Implements the P0-03 ports for unit tests, the offline profile and any
process that must run without PostgreSQL. It enforces the exact registry
semantics documented in ``ports.py`` -- idempotent identical-content writes,
``DuplicateRecordError`` on content conflicts, CAS on alias revision and
version status, write-once verified snapshots -- so a backend that passes the
registry conformance scenarios against this adapter must behave identically
at the record level.

Rollback follows the in-memory unit-of-work semantics of the existing
platform: entering the boundary deep-copies the store collections and a
rollback restores them, giving command tests real atomicity without any
database.
"""

from __future__ import annotations

import copy
import threading
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from audio_harness.contracts import (
    AliasKind,
    HarnessAlias,
    HarnessPackage,
    HarnessSnapshot,
    HarnessVersion,
    LifecycleStatus,
)

from .errors import (
    AliasConflictError,
    DuplicateRecordError,
    NestedRegistryUnitOfWorkError,
    SnapshotIntegrityError,
    VersionTransitionConflictError,
)
from .ports import AliasEntry

_current: ContextVar[InMemoryRegistryUnitOfWork | None] = ContextVar(
    "audio_harness_current_registry_uow", default=None
)


class InMemoryHarnessRegistry:
    """Low-level registry store guarded by one re-entrant lock."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self._packages: dict[str, HarnessPackage] = {}
        self._versions: dict[str, HarnessVersion] = {}
        self._aliases: dict[tuple[str, str], AliasEntry] = {}
        self._snapshots: dict[str, HarnessSnapshot] = {}
        self._snapshots_by_hash: dict[str, str] = {}

    def unit_of_work(self) -> InMemoryRegistryUnitOfWork:
        """Construct a new command boundary without opening anything."""
        return InMemoryRegistryUnitOfWork(self)

    # ----------------------------------------------------------- packages

    def add_package(self, package: HarnessPackage) -> HarnessPackage:
        with self.lock:
            existing = self._packages.get(package.package_id)
            if existing is not None:
                if existing == package:
                    return existing
                raise DuplicateRecordError(
                    f"package {package.package_id} already registered with different content"
                )
            self._packages[package.package_id] = package
            return package

    def get_package(self, package_id: str) -> HarnessPackage | None:
        with self.lock:
            return self._packages.get(package_id)

    def list_packages(self) -> tuple[HarnessPackage, ...]:
        with self.lock:
            return tuple(
                self._packages[key]
                for key in sorted(
                    self._packages, key=lambda k: (str(self._packages[k].created_at), k)
                )
            )

    # ----------------------------------------------------------- versions

    def add_version(self, version: HarnessVersion) -> HarnessVersion:
        with self.lock:
            existing = self._versions.get(version.version_id)
            if existing is not None:
                if existing == version:
                    return existing
                raise DuplicateRecordError(
                    f"version {version.version_id} is immutable and was registered "
                    "with different content"
                )
            if version.package_id not in self._packages:
                raise KeyError(version.package_id)
            self._versions[version.version_id] = version
            return version

    def get_version(self, version_id: str) -> HarnessVersion | None:
        with self.lock:
            return self._versions.get(version_id)

    def list_versions_for_package(self, package_id: str) -> tuple[HarnessVersion, ...]:
        with self.lock:
            matches = [v for v in self._versions.values() if v.package_id == package_id]
            return tuple(sorted(matches, key=lambda v: (v.created_at, v.version_id)))

    def transition_version_status(
        self,
        version_id: str,
        *,
        to: LifecycleStatus,
        at: str,
        expected_status: LifecycleStatus,
    ) -> HarnessVersion:
        with self.lock:
            version = self._versions.get(version_id)
            if version is None:
                raise KeyError(version_id)
            if version.status != expected_status:
                raise VersionTransitionConflictError(
                    f"{version_id} moved on: expected status "
                    f"{expected_status.value}, found {version.status.value}"
                )
            moved = version.transition(to, at)
            self._versions[version_id] = moved
            return moved

    # ------------------------------------------------------------ aliases

    def set_alias(self, alias: HarnessAlias, *, expected_revision: int) -> AliasEntry:
        if expected_revision < 0:
            raise ValueError("expected_revision must be >= 0")
        with self.lock:
            if alias.version_id not in self._versions:
                raise KeyError(alias.version_id)
            key = (alias.package_id, alias.alias.value)
            current = self._aliases.get(key)
            current_revision = current.revision if current is not None else 0
            if current_revision != expected_revision:
                raise AliasConflictError(
                    f"alias {alias.package_id}/{alias.alias.value} moved on: expected "
                    f"revision {expected_revision}, found {current_revision}"
                )
            entry = AliasEntry(alias=alias, revision=expected_revision + 1)
            self._aliases[key] = entry
            return entry

    def get_alias(self, package_id: str, alias: AliasKind) -> AliasEntry | None:
        with self.lock:
            return self._aliases.get((package_id, alias.value))

    def list_aliases_for_package(self, package_id: str) -> tuple[AliasEntry, ...]:
        with self.lock:
            entries = [e for (pkg, _), e in self._aliases.items() if pkg == package_id]
            return tuple(sorted(entries, key=lambda e: (e.alias.package_id, e.alias.alias.value)))

    # ---------------------------------------------------------- snapshots

    def add_snapshot(self, snapshot: HarnessSnapshot) -> HarnessSnapshot:
        if not snapshot.verify_integrity():
            raise SnapshotIntegrityError(
                f"snapshot {snapshot.snapshot_id} fails its own content hash"
            )
        with self.lock:
            existing = self._snapshots.get(snapshot.snapshot_id)
            if existing is not None:
                if existing == snapshot:
                    return existing
                raise DuplicateRecordError(
                    f"snapshot {snapshot.snapshot_id} is immutable and was registered "
                    "with different content"
                )
            owner = self._snapshots_by_hash.get(snapshot.content_hash or "")
            if owner is not None and owner != snapshot.snapshot_id:
                raise DuplicateRecordError(
                    f"snapshot content {snapshot.content_hash} is already registered as {owner}"
                )
            self._snapshots[snapshot.snapshot_id] = snapshot
            self._snapshots_by_hash[snapshot.content_hash or ""] = snapshot.snapshot_id
            return snapshot

    def get_snapshot(self, snapshot_id: str) -> HarnessSnapshot | None:
        with self.lock:
            return self._snapshots.get(snapshot_id)

    def get_latest_snapshot_for_version(self, version_id: str) -> HarnessSnapshot | None:
        with self.lock:
            matches = [s for s in self._snapshots.values() if s.version_id == version_id]
            if not matches:
                return None
            return max(matches, key=lambda s: (s.compiled_at, s.snapshot_id))


class InMemoryPackageRepository:
    def __init__(self, store: InMemoryHarnessRegistry) -> None:
        self.store = store

    def add(self, package: HarnessPackage) -> HarnessPackage:
        return self.store.add_package(package)

    def get(self, package_id: str) -> HarnessPackage | None:
        return self.store.get_package(package_id)

    def list(self) -> tuple[HarnessPackage, ...]:
        return self.store.list_packages()


class InMemoryVersionRepository:
    def __init__(self, store: InMemoryHarnessRegistry) -> None:
        self.store = store

    def add(self, version: HarnessVersion) -> HarnessVersion:
        return self.store.add_version(version)

    def get(self, version_id: str) -> HarnessVersion | None:
        return self.store.get_version(version_id)

    def list_for_package(self, package_id: str) -> tuple[HarnessVersion, ...]:
        return self.store.list_versions_for_package(package_id)

    def transition_status(
        self,
        version_id: str,
        *,
        to: LifecycleStatus,
        at: str,
        expected_status: LifecycleStatus,
    ) -> HarnessVersion:
        return self.store.transition_version_status(
            version_id, to=to, at=at, expected_status=expected_status
        )


class InMemoryAliasRepository:
    def __init__(self, store: InMemoryHarnessRegistry) -> None:
        self.store = store

    def set(self, alias: HarnessAlias, *, expected_revision: int) -> AliasEntry:
        return self.store.set_alias(alias, expected_revision=expected_revision)

    def get(self, package_id: str, alias: AliasKind) -> AliasEntry | None:
        return self.store.get_alias(package_id, alias)

    def list_for_package(self, package_id: str) -> tuple[AliasEntry, ...]:
        return self.store.list_aliases_for_package(package_id)


class InMemorySnapshotRepository:
    def __init__(self, store: InMemoryHarnessRegistry) -> None:
        self.store = store

    def add(self, snapshot: HarnessSnapshot) -> HarnessSnapshot:
        return self.store.add_snapshot(snapshot)

    def get(self, snapshot_id: str) -> HarnessSnapshot | None:
        return self.store.get_snapshot(snapshot_id)

    def get_for_version(self, version_id: str) -> HarnessSnapshot | None:
        return self.store.get_latest_snapshot_for_version(version_id)


@dataclass
class InMemoryRegistryUnitOfWork:
    """Command boundary with deep-copy snapshot rollback semantics."""

    store: InMemoryHarnessRegistry
    _token: object | None = None
    _entered: bool = False
    _completed: bool = False
    _snapshot: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        self._packages = InMemoryPackageRepository(self.store)
        self._versions = InMemoryVersionRepository(self.store)
        self._aliases = InMemoryAliasRepository(self.store)
        self._snapshots = InMemorySnapshotRepository(self.store)

    @property
    def packages(self) -> InMemoryPackageRepository:
        return self._packages

    @property
    def versions(self) -> InMemoryVersionRepository:
        return self._versions

    @property
    def aliases(self) -> InMemoryAliasRepository:
        return self._aliases

    @property
    def snapshots(self) -> InMemorySnapshotRepository:
        return self._snapshots

    def __enter__(self) -> InMemoryRegistryUnitOfWork:
        if _current.get() is not None:
            raise NestedRegistryUnitOfWorkError("nested units of work are not supported")
        self._snapshot = {
            "_packages": copy.deepcopy(self.store._packages),
            "_versions": copy.deepcopy(self.store._versions),
            "_aliases": copy.deepcopy(self.store._aliases),
            "_snapshots": copy.deepcopy(self.store._snapshots),
            "_snapshots_by_hash": dict(self.store._snapshots_by_hash),
        }
        self._token = _current.set(self)
        self._entered = True
        self._completed = False
        return self

    def commit(self) -> None:
        if not self._entered:
            raise RuntimeError("unit of work is not active")
        if self._completed:
            raise RuntimeError("unit of work is already closed")
        self._snapshot = None
        self._completed = True

    def rollback(self) -> None:
        if not self._entered:
            raise RuntimeError("unit of work is not active")
        if self._completed:
            return
        if self._snapshot is not None:
            with self.store.lock:
                for name, value in self._snapshot.items():
                    setattr(self.store, name, copy.deepcopy(value))
            self._snapshot = None
        self._completed = True

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        try:
            if exc_type is not None or not self._completed:
                self.rollback()
        finally:
            if self._token is not None:
                _current.reset(self._token)  # type: ignore[arg-type]
            self._entered = False


__all__ = [
    "InMemoryAliasRepository",
    "InMemoryHarnessRegistry",
    "InMemoryPackageRepository",
    "InMemoryRegistryUnitOfWork",
    "InMemorySnapshotRepository",
    "InMemoryVersionRepository",
]
