"""Persistence infrastructure for the Harness registry bounded context (P0-03).

Exports the SQLAlchemy store, the command-level unit of work, the scoped
repository adapters and the read-model builders. This package speaks canonical
payload mappings and does NOT import ``audio_harness`` (see
``tests/test_boundary.py``); the framework-neutral ports and the in-memory
adapter live in ``audio_harness.persistence``.
"""

from .harness_read_models import (
    alias_resolution_view,
    package_registry_view,
    version_snapshot_pin_view,
)
from .harness_registry import HarnessRegistryStore
from .harness_unit_of_work import HarnessRegistryUnitOfWork, NestedHarnessUnitOfWorkError
from .repositories import (
    HarnessAliasRepository,
    HarnessPackageRepository,
    HarnessSnapshotRepository,
    HarnessVersionRepository,
)

__all__ = [
    "HarnessRegistryStore",
    "HarnessRegistryUnitOfWork",
    "NestedHarnessUnitOfWorkError",
    "HarnessPackageRepository",
    "HarnessVersionRepository",
    "HarnessAliasRepository",
    "HarnessSnapshotRepository",
    "alias_resolution_view",
    "package_registry_view",
    "version_snapshot_pin_view",
]
