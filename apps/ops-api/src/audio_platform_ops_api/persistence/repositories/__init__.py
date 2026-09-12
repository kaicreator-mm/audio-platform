"""Concrete scoped Harness repository adapters over the registry store.

One module per aggregate (mirroring ``burmese_music.persistence.repositories``).
The unit of work binds these; no grab-bag repository facade exists for the
Harness context (A12, hard invariant 7).
"""

from .aliases import HarnessAliasRepository
from .packages import HarnessPackageRepository
from .snapshots import HarnessSnapshotRepository
from .versions import HarnessVersionRepository

__all__ = [
    "HarnessAliasRepository",
    "HarnessPackageRepository",
    "HarnessSnapshotRepository",
    "HarnessVersionRepository",
]
