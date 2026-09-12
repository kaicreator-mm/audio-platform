"""``audio_harness.persistence`` -- registry persistence ports and adapters.

The P0-03 framework-neutral half of Harness persistence: scoped repository
ports (:mod:`.ports`), the registry error taxonomy (:mod:`.errors`) and a
thread-safe in-memory registry (:mod:`.memory`) implementing the ports for
tests and the offline profile.

The PostgreSQL adapter lives in the application infrastructure (it persists
canonical payloads via SQLAlchemy); it is bound to these same semantics. See
``docs/architecture/DOMAIN-HARNESS.md`` and ADR-0033 for the freeze and
authoring/runtime separation this module preserves: alias revision counters
are registry-side state and never enter a contract payload or content hash.
"""

from __future__ import annotations

from .audit import (
    AliasAuditEntry,
    AliasAuditLog,
    InMemoryAliasAuditLog,
)
from .errors import (
    AliasConflictError,
    DuplicateRecordError,
    NestedRegistryUnitOfWorkError,
    RegistryConflictError,
    SnapshotIntegrityError,
    VersionTransitionConflictError,
)
from .memory import (
    InMemoryAliasRepository,
    InMemoryHarnessRegistry,
    InMemoryPackageRepository,
    InMemoryRegistryUnitOfWork,
    InMemorySnapshotRepository,
    InMemoryVersionRepository,
)
from .ports import (
    AliasEntry,
    HarnessAliasRepository,
    HarnessPackageRepository,
    HarnessRegistryUnitOfWork,
    HarnessSnapshotRepository,
    HarnessVersionRepository,
)

__all__ = [
    # audit
    "AliasAuditEntry",
    "AliasAuditLog",
    "InMemoryAliasAuditLog",
    # errors
    "AliasConflictError",
    "DuplicateRecordError",
    "NestedRegistryUnitOfWorkError",
    "RegistryConflictError",
    "SnapshotIntegrityError",
    "VersionTransitionConflictError",
    # ports
    "AliasEntry",
    "HarnessAliasRepository",
    "HarnessPackageRepository",
    "HarnessRegistryUnitOfWork",
    "HarnessSnapshotRepository",
    "HarnessVersionRepository",
    # in-memory adapter
    "InMemoryAliasRepository",
    "InMemoryHarnessRegistry",
    "InMemoryPackageRepository",
    "InMemoryRegistryUnitOfWork",
    "InMemorySnapshotRepository",
    "InMemoryVersionRepository",
]
