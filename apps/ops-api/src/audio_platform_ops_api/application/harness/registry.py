"""The Harness registry ports bound to the SQLAlchemy store (P0-09).

The store (``audio_platform_ops_api.persistence``) speaks canonical payload
mappings and deliberately never imports ``audio_harness``; this module is the
contracts-owning adapter placed over it (the production counterpart of the
``_BoundRegistry`` test harness in ``tests/test_harness_persistence_sqlite.py``):

* rows are bound back to frozen contract records with
  ``audio_harness.contracts.from_payload`` and encoded with ``to_payload``;
* the store's stable error codes are translated onto the port error taxonomy
  (``duplicate_record`` -> ``DuplicateRecordError``, ...) so the P0-05
  resolve-once / move_alias functions can run against the SQL backend;
* snapshot integrity is verified before write and after read (recomputing the
  content hash is a contracts-owning concern; the store persists opaque
  content);
* the alias audit port (``AliasAuditLog``) is bound to the store's append-only
  audit table, joining the caller's unit-of-work transaction when opened
  inside one.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from audio_harness import contracts as hc
from audio_harness.persistence import (
    AliasConflictError,
    AliasEntry,
    DuplicateRecordError,
    SnapshotIntegrityError,
    VersionTransitionConflictError,
)
from audio_harness.persistence.audit import AliasAuditEntry, AliasAuditLog

_ERROR_TRANSLATION: dict[str, type[BaseException]] = {
    "duplicate_record": DuplicateRecordError,
    "alias_revision_conflict": AliasConflictError,
    "version_status_conflict": VersionTransitionConflictError,
    "snapshot_integrity": SnapshotIntegrityError,
}


def _translate(exc: RuntimeError) -> BaseException:
    """Map a store error code onto the port error taxonomy."""
    code = str(exc)
    kind = _ERROR_TRANSLATION.get(code)
    if kind is not None:
        return kind(code)
    if code == "invalid_transition":
        # The frozen lifecycle state machine rejects the jump.
        return hc.LifecycleViolation(code)
    return exc


def _guard(fn: Any) -> Any:
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except RuntimeError as exc:
            raise _translate(exc) from exc

    return wrapper


def _bind_package(row: Mapping[str, Any]) -> hc.HarnessPackage:
    return hc.from_payload(
        hc.HarnessPackage,
        {
            "schema": hc.SCHEMA_PACKAGE,
            "package_id": row["package_id"],
            "display_name": row["display_name"],
            "description": row["description"],
            "depends_on": list(row["depends_on"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        },
    )


def _bind_version(row: Mapping[str, Any]) -> hc.HarnessVersion:
    payload = {
        "schema": hc.SCHEMA_VERSION,
        "package_id": row["package_id"],
        "version": row["version"],
        "status": row["status"],
        "execution_mode": row["execution_mode"],
        "risk_level": row["risk_level"],
        "primitive_ids": list(row["primitive_ids"]),
        "created_at": row["created_at"],
        "created_by": row["created_by"],
    }
    if row.get("updated_at") is not None:
        payload["updated_at"] = row["updated_at"]
    return hc.from_payload(hc.HarnessVersion, payload)


def _bind_alias(row: Mapping[str, Any]) -> AliasEntry:
    record = hc.from_payload(
        hc.HarnessAlias,
        {
            "schema": hc.SCHEMA_ALIAS,
            "package_id": row["package_id"],
            "alias": row["alias"],
            "version_id": row["version_id"],
            "updated_at": row["updated_at"],
            "updated_by": row["updated_by"],
        },
    )
    return AliasEntry(alias=record, revision=int(row["revision"]))


def _bind_snapshot(row: Mapping[str, Any]) -> hc.HarnessSnapshot:
    return hc.from_payload(hc.HarnessSnapshot, dict(row["payload"]))


class BoundPackages:
    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def add(self, package: hc.HarnessPackage) -> hc.HarnessPackage:
        return _bind_package(_guard(self._inner.add)(hc.to_payload(package)))

    def get(self, package_id: str) -> hc.HarnessPackage | None:
        row = self._inner.get(package_id)
        return _bind_package(row) if row is not None else None

    def list(self) -> tuple[hc.HarnessPackage, ...]:
        return tuple(_bind_package(row) for row in self._inner.list())


class BoundVersions:
    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def add(self, version: hc.HarnessVersion) -> hc.HarnessVersion:
        return _bind_version(_guard(self._inner.add)(hc.to_payload(version)))

    def get(self, version_id: str) -> hc.HarnessVersion | None:
        row = self._inner.get(version_id)
        return _bind_version(row) if row is not None else None

    def list_for_package(self, package_id: str) -> tuple[hc.HarnessVersion, ...]:
        return tuple(_bind_version(row) for row in self._inner.list_for_package(package_id))

    def transition_status(
        self,
        version_id: str,
        *,
        to: hc.LifecycleStatus,
        at: str,
        expected_status: hc.LifecycleStatus,
    ) -> hc.HarnessVersion:
        return _bind_version(
            _guard(self._inner.transition_status)(
                version_id,
                to=str(to),
                at=at,
                expected_status=str(expected_status),
            )
        )


class BoundAliases:
    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def set(self, alias: hc.HarnessAlias, *, expected_revision: int) -> AliasEntry:
        return _bind_alias(
            _guard(self._inner.set)(hc.to_payload(alias), expected_revision=expected_revision)
        )

    def get(self, package_id: str, alias: hc.AliasKind) -> AliasEntry | None:
        row = self._inner.get(package_id, str(alias))
        return _bind_alias(row) if row is not None else None

    def list_for_package(self, package_id: str) -> tuple[AliasEntry, ...]:
        return tuple(_bind_alias(row) for row in self._inner.list_for_package(package_id))


class BoundSnapshots:
    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def add(self, snapshot: hc.HarnessSnapshot) -> hc.HarnessSnapshot:
        # The contracts-owning adapter owns integrity verification: a snapshot
        # that fails its own content hash never reaches storage.
        if not snapshot.verify_integrity():
            raise SnapshotIntegrityError(
                f"snapshot {snapshot.snapshot_id} fails its own content hash"
            )
        row = _guard(self._inner.add)(hc.to_payload(snapshot))
        return _bind_snapshot(row)

    def get(self, snapshot_id: str) -> hc.HarnessSnapshot | None:
        row = self._inner.get(snapshot_id)
        return _bind_snapshot(row) if row is not None else None

    def get_for_version(self, version_id: str) -> hc.HarnessSnapshot | None:
        row = self._inner.get_for_version(version_id)
        return _bind_snapshot(row) if row is not None else None


class BoundHarnessUnitOfWork:
    """The store unit of work exposing contract-record scoped repositories."""

    def __init__(self, store_uow: Any) -> None:
        self._uow = store_uow

    def __enter__(self) -> BoundHarnessUnitOfWork:
        self._uow.__enter__()
        return self

    @property
    def packages(self) -> BoundPackages:
        return BoundPackages(self._uow.packages)

    @property
    def versions(self) -> BoundVersions:
        return BoundVersions(self._uow.versions)

    @property
    def aliases(self) -> BoundAliases:
        return BoundAliases(self._uow.aliases)

    @property
    def snapshots(self) -> BoundSnapshots:
        return BoundSnapshots(self._uow.snapshots)

    def commit(self) -> None:
        self._uow.commit()

    def rollback(self) -> None:
        self._uow.rollback()

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self._uow.__exit__(exc_type, exc_value, traceback)


class BoundHarnessRegistry:
    """The P0-03 registry ports over the SQLAlchemy store via the codec."""

    def __init__(self, store: Any) -> None:
        self.store = store

    def unit_of_work(self) -> BoundHarnessUnitOfWork:
        return BoundHarnessUnitOfWork(self.store.unit_of_work())


class SqlAliasAuditLog:
    """The ``AliasAuditLog`` port over the store's append-only audit table.

    ``append`` executed inside a unit of work joins that transaction, so an
    alias move and its audit row commit or roll back together (the contract
    ``move_alias`` relies on).
    """

    def __init__(self, store: Any) -> None:
        self.store = store

    def append(self, entry: AliasAuditEntry) -> None:
        self.store.append_alias_audit_entry(
            package_id=entry.package_id,
            alias=entry.alias.value,
            from_version_id=entry.from_version_id,
            to_version_id=entry.to_version_id,
            revision=entry.revision,
            updated_at=entry.updated_at,
            updated_by=entry.updated_by,
        )

    def list_for_alias(self, package_id: str, alias: hc.AliasKind) -> tuple[AliasAuditEntry, ...]:
        return tuple(
            AliasAuditEntry(
                package_id=row["package_id"],
                alias=row["alias"],
                from_version_id=row["from_version_id"],
                to_version_id=row["to_version_id"],
                revision=int(row["revision"]),
                updated_at=row["updated_at"],
                updated_by=row["updated_by"],
            )
            for row in self.store.list_alias_audit_entries(package_id, str(alias))
        )


__all__ = [
    "AliasAuditEntry",
    "AliasAuditLog",
    "BoundHarnessRegistry",
    "BoundHarnessUnitOfWork",
    "SqlAliasAuditLog",
]
