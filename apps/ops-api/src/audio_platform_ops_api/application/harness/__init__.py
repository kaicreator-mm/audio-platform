"""Harness registry application use cases (P0-09).

Layering (task Do/Don't): transport -> use case -> port/UoW -> scoped
repository. This package owns the binding between the framework-neutral
``audio_harness`` contracts/ports and the ops-api SQLAlchemy store: rows are
bound back to frozen records with ``audio_harness.contracts.from_payload`` and
the store's stable error codes are translated onto the port error taxonomy.

The exception types the transport maps onto HTTP statuses are re-exported
here so routes depend on this package (not on ``audio_harness`` directly).
"""

from __future__ import annotations

from audio_harness.aliasing import (
    MissingSnapshotError,
    PinVerificationError,
    UnknownAliasError,
    UnresolvableVersionError,
)
from audio_harness.persistence import (
    AliasConflictError,
    DuplicateRecordError,
    SnapshotIntegrityError,
    VersionTransitionConflictError,
)

from .errors import HarnessApplicationError, HarnessCompileError, HarnessEntityNotFoundError
from .registry import BoundHarnessRegistry, BoundHarnessUnitOfWork, SqlAliasAuditLog
from .service import HarnessRegistryService

__all__ = [
    "AliasConflictError",
    "BoundHarnessRegistry",
    "BoundHarnessUnitOfWork",
    "DuplicateRecordError",
    "HarnessApplicationError",
    "HarnessCompileError",
    "HarnessEntityNotFoundError",
    "HarnessRegistryService",
    "MissingSnapshotError",
    "PinVerificationError",
    "SnapshotIntegrityError",
    "SqlAliasAuditLog",
    "UnknownAliasError",
    "UnresolvableVersionError",
    "VersionTransitionConflictError",
]
