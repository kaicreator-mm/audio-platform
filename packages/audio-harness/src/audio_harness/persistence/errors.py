"""Registry persistence error taxonomy (P0-03).

One exception type per failure meaning, mirroring the frozen contract error
style in ``audio_harness.contracts.errors``. These are REGISTRY-side failures:
the contracts validate values, the registry validates identity, concurrency
and integrity of what was stored.

- ``RegistryConflictError`` -- base class: the requested registry change
  collides with durable state (duplicate identity, stale concurrency token).
- ``DuplicateRecordError`` -- an immutable identity (package, version,
  snapshot, snapshot content) was re-registered with DIFFERENT content.
  Re-registering identical content is idempotent and never raises.
- ``AliasConflictError`` -- an alias move was conditioned on a stale
  ``expected_revision``; another writer moved the alias first.
- ``VersionTransitionConflictError`` -- a status transition was conditioned on
  a stale ``expected_status``; another writer transitioned the version first.
- ``SnapshotIntegrityError`` -- a snapshot fails its own content hash
  (tampered payload or corrupt row) and must never be served as truth.
- ``NestedRegistryUnitOfWorkError`` -- a command attempted to open a unit of
  work inside another one in the same context.
"""

from __future__ import annotations


class RegistryConflictError(RuntimeError):
    """Base class: the change collides with durable registry state."""


class DuplicateRecordError(RegistryConflictError):
    """An immutable identity was re-registered with different content."""


class AliasConflictError(RegistryConflictError):
    """An alias move lost the optimistic-concurrency race."""


class VersionTransitionConflictError(RegistryConflictError):
    """A version status transition lost the optimistic-concurrency race."""


class SnapshotIntegrityError(RuntimeError):
    """A snapshot fails its own content hash; the row is not trustworthy."""


class NestedRegistryUnitOfWorkError(RuntimeError):
    """A nested unit of work was opened in the same context."""


__all__ = [
    "AliasConflictError",
    "DuplicateRecordError",
    "NestedRegistryUnitOfWorkError",
    "RegistryConflictError",
    "SnapshotIntegrityError",
    "VersionTransitionConflictError",
]
