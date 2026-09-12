"""Resolve-once alias semantics and immutable snapshot pinning (P0-05; L2 §5).

The registry keeps mutable ``(package, alias kind) -> version`` pointers
(MLflow-style); an operation resolves such a pointer EXACTLY ONCE and
thereafter holds the concrete :class:`HarnessPin` by value. Alias movement,
newer compilations and lifecycle changes after the resolve never reach an
operation that already pinned: :func:`verify_pinned_snapshot` reloads the
pinned ``snapshot_id`` directly and never consults the alias again
(ADR-005 / L2 section 5 chain of custody).

The chain of custody this module owns::

    alias --resolve once--> HarnessVersion --latest snapshot--> HarnessSnapshot
        --hash verify--> HarnessPin --pins--> AudioOperation / OperationEvidence

Failure policy: every resolution failure is fail-closed (a raised
:class:`AliasResolutionError` subclass); there is no "best effort" pin.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from audio_harness.contracts import (
    AliasKind,
    ExecutionMode,
    HarnessAlias,
    HarnessSnapshot,
    LifecycleStatus,
    RiskLevel,
)
from audio_harness.contracts.common import IDENTIFIER_RE, RFC3339_RE
from audio_harness.contracts.errors import ContractValidationError
from audio_harness.contracts.vocabularies import coerce_enum
from audio_harness.persistence import HarnessRegistryUnitOfWork
from audio_harness.persistence.audit import AliasAuditEntry, AliasAuditLog
from audio_harness.persistence.errors import SnapshotIntegrityError
from audio_harness.persistence.ports import AliasEntry

#: sha256 hex digest (the contracts' canonical content hash format).
_CONTENT_HASH_RE = re.compile(r"^[0-9a-f]{64}$")

#: Which version lifecycle statuses each alias kind may resolve to / move to.
#: DEPRECATED is terminal and never resolvable; DRAFT has not entered the
#: evaluation pipeline. ACTIVE is reachable only through SHADOW (frozen
#: lifecycle edges), so the ACTIVE alias accepts nothing but ACTIVE targets,
#: the SHADOW alias tracks the shadow stage, and the CANDIDATE alias points
#: at pre-promotion versions under consideration.
RESOLVABLE_VERSION_STATUSES: dict[AliasKind, frozenset[LifecycleStatus]] = {
    AliasKind.ACTIVE: frozenset({LifecycleStatus.ACTIVE}),
    AliasKind.SHADOW: frozenset({LifecycleStatus.SHADOW}),
    AliasKind.CANDIDATE: frozenset(
        {
            LifecycleStatus.PROPOSED,
            LifecycleStatus.REVIEWED,
            LifecycleStatus.VALIDATED,
        }
    ),
}


class AliasResolutionError(RuntimeError):
    """Base class: the alias -> pin resolution failed and must fail closed."""


class UnknownAliasError(AliasResolutionError):
    """The (package, alias kind) pointer does not exist in the registry."""


class UnresolvableVersionError(AliasResolutionError):
    """The alias target's lifecycle status does not match the alias kind
    (e.g. a DEPRECATED target, or an ACTIVE alias on a SHADOW version)."""


class MissingSnapshotError(AliasResolutionError):
    """The target version has no compiled snapshot (or the pinned snapshot
    id is not in the registry); nothing may run against it."""


class PinVerificationError(AliasResolutionError):
    """A re-loaded snapshot does not match the pin that claims it."""


@dataclass(frozen=True)
class HarnessPin:
    """The resolve-once result: the concrete identity an operation binds to.

    Everything an operation (and its evidence) needs is held BY VALUE; the
    record deliberately carries no way to re-enter the alias. ``alias`` and
    ``alias_revision`` are provenance -- WHICH pointer was resolved at WHICH
    registry revision -- not live references.
    """

    package_id: str
    alias: AliasKind
    alias_revision: int
    version_id: str
    snapshot_id: str
    content_hash: str
    execution_mode: ExecutionMode
    risk_level: RiskLevel
    resolved_at: str

    def __post_init__(self) -> None:
        if not isinstance(self.package_id, str) or not IDENTIFIER_RE.match(self.package_id):
            raise ContractValidationError(
                f"package_id must be a lowercase dotted identifier, got {self.package_id!r}"
            )
        object.__setattr__(self, "alias", coerce_enum(AliasKind, self.alias, "alias kind"))
        if not isinstance(self.alias_revision, int) or self.alias_revision < 1:
            raise ContractValidationError("alias_revision must be a positive integer")
        if not isinstance(self.version_id, str) or not self.version_id.startswith(
            f"{self.package_id}@"
        ):
            raise ContractValidationError(
                f"pin version_id {self.version_id!r} must pin a version of {self.package_id}"
            )
        if not isinstance(self.snapshot_id, str) or not IDENTIFIER_RE.match(self.snapshot_id):
            raise ContractValidationError(
                f"snapshot_id must be a lowercase dotted identifier, got {self.snapshot_id!r}"
            )
        if not isinstance(self.content_hash, str) or not _CONTENT_HASH_RE.match(self.content_hash):
            raise ContractValidationError(
                f"content_hash must be a 64-char lowercase sha256 hex digest, "
                f"got {self.content_hash!r}"
            )
        object.__setattr__(
            self,
            "execution_mode",
            coerce_enum(ExecutionMode, self.execution_mode, "execution mode"),
        )
        object.__setattr__(
            self,
            "risk_level",
            coerce_enum(RiskLevel, self.risk_level, "risk level"),
        )
        if not isinstance(self.resolved_at, str) or not RFC3339_RE.match(self.resolved_at):
            raise ContractValidationError(
                f"resolved_at must be an RFC-3339 timestamp with explicit offset, "
                f"got {self.resolved_at!r}"
            )


def _resolvable_status(kind: AliasKind, status: LifecycleStatus) -> LifecycleStatus | None:
    """The status if resolvable for ``kind``; ``None`` marks a violation."""
    return status if status in RESOLVABLE_VERSION_STATUSES[kind] else None


def resolve_alias(
    uow: HarnessRegistryUnitOfWork,
    *,
    package_id: str,
    alias: AliasKind | str,
    at: str,
) -> HarnessPin:
    """Resolve ``(package_id, alias)`` ONCE into an immutable pin.

    Reads only: the caller may resolve inside a unit of work without
    committing. Raises (fail-closed, never a partial pin):

    * :class:`UnknownAliasError` -- the alias does not exist;
    * :class:`UnresolvableVersionError` -- the target's lifecycle status is
      not valid for the alias kind (DEPRECATED targets always land here);
    * :class:`MissingSnapshotError` -- the version has no compiled snapshot;
    * :class:`SnapshotIntegrityError` -- the stored snapshot fails its own
      content hash (registry corruption; the snapshot store already rejects
      such writes, so this is a tamper alarm).
    """
    kind = coerce_enum(AliasKind, alias, "alias kind")

    entry = uow.aliases.get(package_id, kind)
    if entry is None:
        raise UnknownAliasError(f"alias {package_id}/{kind.value} does not exist")

    version_id = entry.alias.version_id
    version = uow.versions.get(version_id)
    if version is None:
        # set_alias refuses dangling targets, so this is registry corruption.
        raise UnresolvableVersionError(
            f"alias {package_id}/{kind.value} points at missing version {version_id}"
        )
    if _resolvable_status(kind, version.status) is None:
        raise UnresolvableVersionError(
            f"alias {package_id}/{kind.value} cannot resolve version {version_id}: "
            f"status {version.status.value} is not one of "
            f"{sorted(s.value for s in RESOLVABLE_VERSION_STATUSES[kind])}"
        )

    snapshot = uow.snapshots.get_for_version(version_id)
    if snapshot is None:
        raise MissingSnapshotError(f"version {version_id} has no compiled snapshot")
    if not snapshot.verify_integrity():
        raise SnapshotIntegrityError(f"snapshot {snapshot.snapshot_id} fails its own content hash")
    assert snapshot.content_hash is not None  # verify_integrity guarantees this

    return HarnessPin(
        package_id=package_id,
        alias=kind,
        alias_revision=entry.revision,
        version_id=version_id,
        snapshot_id=snapshot.snapshot_id,
        content_hash=snapshot.content_hash,
        execution_mode=version.execution_mode,
        risk_level=version.risk_level,
        resolved_at=at,
    )


def verify_pinned_snapshot(
    uow: HarnessRegistryUnitOfWork,
    pin: HarnessPin,
) -> HarnessSnapshot:
    """Re-load and re-verify the snapshot a pin holds -- by ``snapshot_id`` only.

    This is the resolve-once guarantee made executable: the alias, the
    "latest" compilation of a version and every other mutable pointer are
    bypassed, so post-pin movement cannot silently swap what an operation
    runs against. Raises :class:`MissingSnapshotError` /
    :class:`PinVerificationError` / :class:`SnapshotIntegrityError`.
    """
    snapshot = uow.snapshots.get(pin.snapshot_id)
    if snapshot is None:
        raise MissingSnapshotError(f"pinned snapshot {pin.snapshot_id} is not in the registry")
    if snapshot.version_id != pin.version_id:
        raise PinVerificationError(
            f"snapshot {pin.snapshot_id} belongs to {snapshot.version_id}, "
            f"pin claims {pin.version_id}"
        )
    if snapshot.content_hash != pin.content_hash:
        raise PinVerificationError(
            f"snapshot {pin.snapshot_id} hash {snapshot.content_hash} does not match "
            f"the pinned {pin.content_hash}"
        )
    if not snapshot.verify_integrity():
        raise SnapshotIntegrityError(f"snapshot {pin.snapshot_id} fails its own content hash")
    return snapshot


def move_alias(
    uow: HarnessRegistryUnitOfWork,
    audit: AliasAuditLog,
    *,
    package_id: str,
    alias: AliasKind | str,
    to_version_id: str,
    expected_revision: int,
    moved_by: str,
    at: str,
) -> AliasEntry:
    """Move an alias to ``to_version_id`` under CAS and record the audit entry.

    The move is validated exactly like a resolve (the target's lifecycle
    status must fit the alias kind), CAS-guarded on ``expected_revision``
    (stale tokens raise the registry's ``AliasConflictError``), and audited
    with the full from/to chain. The audit entry is appended only after the
    registry accepted the move, so a losing CAS leaves no audit row; the
    caller owns the unit of work and must commit for both to become durable
    together.
    """
    kind = coerce_enum(AliasKind, alias, "alias kind")

    # The contract record itself rejects malformed ids and cross-package
    # targets before any registry state is consulted.
    moved = HarnessAlias(
        package_id=package_id,
        alias=kind,
        version_id=to_version_id,
        updated_at=at,
        updated_by=moved_by,
    )

    target = uow.versions.get(to_version_id)
    if target is None:
        raise KeyError(to_version_id)
    if _resolvable_status(kind, target.status) is None:
        raise UnresolvableVersionError(
            f"alias {package_id}/{kind.value} cannot move to {to_version_id}: "
            f"status {target.status.value} is not one of "
            f"{sorted(s.value for s in RESOLVABLE_VERSION_STATUSES[kind])}"
        )

    current = uow.aliases.get(package_id, kind)
    from_version_id = current.alias.version_id if current is not None else None

    entry = uow.aliases.set(moved, expected_revision=expected_revision)
    audit.append(
        AliasAuditEntry(
            package_id=package_id,
            alias=kind,
            from_version_id=from_version_id,
            to_version_id=to_version_id,
            revision=entry.revision,
            updated_at=at,
            updated_by=moved_by,
        )
    )
    return entry


__all__ = [
    "AliasResolutionError",
    "AliasAuditEntry",
    "HarnessPin",
    "MissingSnapshotError",
    "PinVerificationError",
    "RESOLVABLE_VERSION_STATUSES",
    "UnknownAliasError",
    "UnresolvableVersionError",
    "move_alias",
    "resolve_alias",
    "verify_pinned_snapshot",
]
