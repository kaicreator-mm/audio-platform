"""Scoped repository ports and the unit-of-work protocol (P0-03).

The contract-freeze owns WHAT a Harness record is; this module owns HOW the
registry is accessed: one narrow port per aggregate, one explicit unit-of-work
boundary (A12: Use Case -> Port/UoW -> Scoped Repository). The protocol
surface is deliberately small and typed against frozen contract records, so
the compiler (P0-04), the resolver (P0-05) and the application API (P0-09)
can consume any backend that satisfies these ports.

Framework neutrality (ADR-0033): no SQLAlchemy / FastAPI / Pydantic here.
The PostgreSQL adapter lives in the application infrastructure and persists
canonical payloads as opaque immutable JSON; anything that owns the contracts
binds stored payloads back to records with
``audio_harness.contracts.from_payload``.

Registry-side semantics every backend MUST implement:

* ``add`` is idempotent for identical content and returns the stored record;
  re-registering the same immutable identity with different content raises
  :class:`~audio_harness.persistence.errors.DuplicateRecordError`.
* ``HarnessVersionRepository.transition_status`` is a compare-and-set on
  ``expected_status`` and validates the frozen lifecycle edges (a violation
  raises the contract's ``LifecycleViolation``). The returned record is a NEW
  ``HarnessVersion``; identity never changes (A04).
* ``HarnessAliasRepository.set`` is a compare-and-set on ``expected_revision``
  (revision 0 means "alias absent"). Every successful set returns the new
  entry with ``revision + 1``; a stale token raises ``AliasConflictError``.
  The alias target version must already exist (``KeyError`` otherwise) (A05).
* Snapshots are write-once. A backend rejects a snapshot whose content hash
  does not verify and serves stored snapshots with their hash intact so
  consumers can re-verify (``HarnessSnapshot.verify_integrity``).

Alias revision counters and any other concurrency bookkeeping are
REGISTRY-side state (like ``AUTHORING_ONLY_FIELDS``): they never enter a
contract payload and never change a content hash.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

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
    SnapshotIntegrityError,
    VersionTransitionConflictError,
)


@dataclass(frozen=True)
class AliasEntry:
    """A stored alias plus its registry-side concurrency token.

    ``revision`` starts at 1 for the initial set and increases by one on every
    successful move. ``revision == 0`` is only ever used as the
    ``expected_revision`` that creates an alias.
    """

    alias: HarnessAlias
    revision: int


class HarnessPackageRepository(Protocol):
    """Registry packages (mutable display/description metadata only)."""

    def add(self, package: HarnessPackage) -> HarnessPackage: ...

    def get(self, package_id: str) -> HarnessPackage | None: ...

    def list(self) -> tuple[HarnessPackage, ...]: ...


class HarnessVersionRepository(Protocol):
    """Immutable package versions; only ``status``/``updated_at`` may move."""

    def add(self, version: HarnessVersion) -> HarnessVersion: ...

    def get(self, version_id: str) -> HarnessVersion | None: ...

    def list_for_package(self, package_id: str) -> tuple[HarnessVersion, ...]: ...

    def transition_status(
        self,
        version_id: str,
        *,
        to: LifecycleStatus,
        at: str,
        expected_status: LifecycleStatus,
    ) -> HarnessVersion:
        """Move ``version_id`` from ``expected_status`` to ``to`` (CAS)."""
        ...


class HarnessAliasRepository(Protocol):
    """Mutable (package, alias) -> version pointers with CAS moves."""

    def set(self, alias: HarnessAlias, *, expected_revision: int) -> AliasEntry: ...

    def get(self, package_id: str, alias: AliasKind) -> AliasEntry | None: ...

    def list_for_package(self, package_id: str) -> tuple[AliasEntry, ...]: ...


class HarnessSnapshotRepository(Protocol):
    """Write-once, content-addressed compiled snapshots."""

    def add(self, snapshot: HarnessSnapshot) -> HarnessSnapshot: ...

    def get(self, snapshot_id: str) -> HarnessSnapshot | None: ...

    def get_for_version(self, version_id: str) -> HarnessSnapshot | None:
        """The latest compilation of ``version_id`` by ``compiled_at``."""
        ...


class HarnessRegistryUnitOfWork(Protocol):
    """One outer transaction owned by a Harness application command.

    Scoped repositories are only valid inside the boundary; ``commit`` makes
    the changes durable, leaving the context manager without an explicit
    commit (or with an exception) rolls everything back.
    """

    @property
    def packages(self) -> HarnessPackageRepository: ...

    @property
    def versions(self) -> HarnessVersionRepository: ...

    @property
    def aliases(self) -> HarnessAliasRepository: ...

    @property
    def snapshots(self) -> HarnessSnapshotRepository: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...

    def __enter__(self) -> HarnessRegistryUnitOfWork: ...

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None: ...


__all__ = [
    "AliasConflictError",
    "AliasEntry",
    "DuplicateRecordError",
    "HarnessAliasRepository",
    "HarnessPackageRepository",
    "HarnessRegistryUnitOfWork",
    "HarnessSnapshotRepository",
    "HarnessVersionRepository",
    "SnapshotIntegrityError",
    "VersionTransitionConflictError",
]
