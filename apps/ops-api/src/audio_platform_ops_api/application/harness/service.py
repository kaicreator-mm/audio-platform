"""Harness registry application use cases (P0-09).

One class, one method per use case, each owning exactly one unit of work (or
one read-model query set). The use cases are the only surface transport may
call: routes never touch repositories, the store or ``LibraryService``
(acceptance criteria). Domain decisions stay in the framework-neutral
harness package -- ``compile_snapshot`` (P0-04) for authoring -> snapshot,
``resolve_alias`` / ``move_alias`` (P0-05) for resolve-once and guarded CAS
promotion; this service only composes them with the registry and the read
models.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from audio_harness import contracts as hc
from audio_harness.aliasing import move_alias, resolve_alias
from audio_harness.compiler import (
    COMPILER_VERSION,
    CompilerError,
    PackageAuthoring,
    compile_snapshot,
)

from ...persistence import (
    alias_resolution_view,
    package_registry_view,
    version_snapshot_pin_view,
)
from .errors import HarnessCompileError, HarnessEntityNotFoundError
from .registry import BoundHarnessRegistry, SqlAliasAuditLog


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _pin_payload(pin: Any) -> dict[str, Any]:
    return {
        "package_id": pin.package_id,
        "alias": pin.alias.value,
        "alias_revision": pin.alias_revision,
        "version_id": pin.version_id,
        "snapshot_id": pin.snapshot_id,
        "content_hash": pin.content_hash,
        "execution_mode": pin.execution_mode.value,
        "risk_level": pin.risk_level.value,
        "resolved_at": pin.resolved_at,
    }


def _package_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """Decode the package row's JSON column for the wire (the read model
    returns the stored ``depends_on_json`` verbatim)."""

    package = dict(entry["package"])
    package["depends_on"] = json.loads(package.pop("depends_on_json"))
    return {**entry, "package": package}


def _snapshot_receipt(snapshot: hc.HarnessSnapshot) -> dict[str, Any]:
    return {
        "snapshot_id": snapshot.snapshot_id,
        "package_id": snapshot.package_id,
        "version_id": snapshot.version_id,
        "compiler_version": snapshot.compiler_version,
        "compiled_at": snapshot.compiled_at,
        "content_hash": snapshot.content_hash,
        "primitives": [primitive.primitive_id for primitive in snapshot.primitives],
        "rules": [rule.rule_id for rule in snapshot.rules],
    }


class HarnessRegistryService:
    """Use cases over one Harness registry store (composition-root wired)."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self.registry = BoundHarnessRegistry(store)
        self.audit = SqlAliasAuditLog(store)

    # ------------------------------------------------------------ port access

    def unit_of_work(self) -> Any:
        """The bound registry unit of work (seed tooling, future operations).

        Application commands below each own their unit of work internally;
        this seam exists for registry seeding (P0-12) and tests, mirroring
        the backend-neutral scenario drivers.
        """

        return self.registry.unit_of_work()

    # ------------------------------------------------------------------ reads

    def list_packages(self) -> list[dict[str, Any]]:
        with self.store.engine.connect() as conn:
            view = package_registry_view(
                conn,
                packages=self.store.harness_packages,
                versions=self.store.harness_versions,
                aliases=self.store.harness_aliases,
            )
        return [_package_entry(entry) for entry in view]

    def get_package(self, package_id: str) -> dict[str, Any]:
        with self.store.engine.connect() as conn:
            view = package_registry_view(
                conn,
                packages=self.store.harness_packages,
                versions=self.store.harness_versions,
                aliases=self.store.harness_aliases,
                package_id=package_id,
            )
        if not view:
            raise HarnessEntityNotFoundError("package", package_id)
        return _package_entry(view[0])

    def _require_package(self, package_id: str) -> None:
        if self.store.get_package(package_id) is None:
            raise HarnessEntityNotFoundError("package", package_id)

    def list_versions(self, package_id: str) -> list[dict[str, Any]]:
        self._require_package(package_id)
        versions = self.store.list_versions_for_package(package_id)
        with self.store.engine.connect() as conn:
            pins = version_snapshot_pin_view(
                conn,
                snapshots=self.store.harness_snapshots,
                version_ids=[version["version_id"] for version in versions],
            )
        return [
            {**version, "latest_snapshot": pins.get(version["version_id"])} for version in versions
        ]

    def get_version(self, package_id: str, version: str) -> dict[str, Any]:
        self._require_package(package_id)
        version_id = f"{package_id}@{version}"
        found = self.store.get_version(version_id)
        if found is None:
            raise HarnessEntityNotFoundError("version", version_id)
        with self.store.engine.connect() as conn:
            pins = version_snapshot_pin_view(
                conn, snapshots=self.store.harness_snapshots, version_ids=[version_id]
            )
        return {**found, "latest_snapshot": pins.get(version_id)}

    def list_snapshots(self, package_id: str) -> list[dict[str, Any]]:
        self._require_package(package_id)
        return self.store.list_snapshots_for_package(package_id)

    def get_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        found = self.store.get_snapshot(snapshot_id)
        if found is None:
            raise HarnessEntityNotFoundError("snapshot", snapshot_id)
        return found

    def list_aliases(self, package_id: str) -> list[dict[str, Any]]:
        self._require_package(package_id)
        return self.store.list_aliases_for_package(package_id)

    def get_alias(self, package_id: str, alias: str) -> dict[str, Any]:
        self._require_package(package_id)
        with self.store.engine.connect() as conn:
            resolved = alias_resolution_view(
                conn,
                aliases=self.store.harness_aliases,
                versions=self.store.harness_versions,
                package_id=package_id,
                alias=alias,
            )
        if resolved is None:
            raise HarnessEntityNotFoundError("alias", f"{package_id}/{alias}")
        return resolved

    def alias_audit(self, package_id: str, alias: str) -> list[dict[str, Any]]:
        """The append-only move history of one alias (empty when no move was
        ever recorded; the audit trail, not alias existence)."""

        kind = hc.AliasKind(alias)
        return [
            {
                "package_id": entry.package_id,
                "alias": entry.alias.value,
                "from_version_id": entry.from_version_id,
                "to_version_id": entry.to_version_id,
                "revision": entry.revision,
                "updated_at": entry.updated_at,
                "updated_by": entry.updated_by,
            }
            for entry in self.audit.list_for_alias(package_id, kind)
        ]

    # --------------------------------------------------------------- commands

    def compile_version(
        self,
        package_id: str,
        version: str,
        *,
        snapshot_id: str,
        primitives: list[dict[str, Any]],
        rules: list[dict[str, Any]],
        required_tools: list[str],
        tool_catalog: dict[str, list[str]] | None,
        compiled_at: str | None = None,
        compiler_version: str | None = None,
    ) -> dict[str, Any]:
        """Compile one registered version's authoring state into a snapshot
        and store it write-once (P0-04 compiler; identity is a registry
        input). Re-compiling identical content under the same ``snapshot_id``
        is idempotent; the same id with different content is a conflict.
        """

        primitive_records = tuple(
            hc.from_payload(hc.HarnessPrimitive, dict(primitive)) for primitive in primitives
        )
        rule_records = tuple(hc.from_payload(hc.Rule, dict(rule)) for rule in rules)
        with self.registry.unit_of_work() as uow:
            package = uow.packages.get(package_id)
            if package is None:
                raise HarnessEntityNotFoundError("package", package_id)
            version_record = uow.versions.get(f"{package_id}@{version}")
            if version_record is None:
                raise HarnessEntityNotFoundError("version", f"{package_id}@{version}")
            try:
                root = PackageAuthoring(
                    package=package,
                    version=version_record,
                    primitives=primitive_records,
                    rules=rule_records,
                    required_tools=tuple(required_tools),
                )
                corpus = self._dependency_corpus(uow, root)
                snapshot = compile_snapshot(
                    corpus,
                    package_id,
                    snapshot_id=snapshot_id,
                    compiled_at=compiled_at or _now(),
                    compiler_version=compiler_version or COMPILER_VERSION,
                    tool_catalog=tool_catalog,
                )
            except CompilerError as exc:
                raise HarnessCompileError(str(exc)) from exc
            stored = uow.snapshots.add(snapshot)
            uow.commit()
        return _snapshot_receipt(stored)

    def _dependency_corpus(self, uow: Any, root: PackageAuthoring) -> dict[str, PackageAuthoring]:
        """Authoring corpus for compilation: the request's root state plus the
        registry's durable truth for every dependency package (latest version,
        no authoring state -- dependency closure validates package-level
        availability; only the root's released primitives travel in the
        snapshot).
        """

        corpus = {root.package.package_id: root}
        pending = list(root.package.depends_on)
        while pending:
            dep_id = pending.pop(0)
            if dep_id in corpus:
                continue
            dep_package = uow.packages.get(dep_id)
            if dep_package is None:
                raise HarnessCompileError(
                    f"package {root.package.package_id!r} depends on {dep_id!r}, "
                    "which is not registered"
                )
            dep_versions = uow.versions.list_for_package(dep_id)
            if not dep_versions:
                raise HarnessCompileError(f"dependency package {dep_id!r} has no versions")
            latest = max(dep_versions, key=lambda record: (record.created_at, record.version))
            corpus[dep_id] = PackageAuthoring(package=dep_package, version=latest)
            pending.extend(dep_package.depends_on)
        return corpus

    def resolve(self, package_id: str, alias: str) -> dict[str, Any]:
        """Resolve ``(package_id, alias)`` ONCE into an immutable pin (P0-05).

        Read-only: no unit-of-work commit. Fails closed on unknown alias,
        lifecycle-inappropriate target, missing snapshot or tampered content.
        """

        with self.registry.unit_of_work() as uow:
            pin = resolve_alias(uow, package_id=package_id, alias=alias, at=_now())
        return _pin_payload(pin)

    def promote_alias(
        self,
        package_id: str,
        alias: str,
        *,
        version_id: str,
        expected_revision: int,
        moved_by: str,
    ) -> dict[str, Any]:
        """Move an alias to a version under the application guard (P0-05).

        The move is validated (lifecycle status must fit the alias kind),
        CAS-guarded on ``expected_revision`` and audited; the alias row and
        the audit entry commit atomically.
        """

        with self.registry.unit_of_work() as uow:
            entry = move_alias(
                uow,
                self.audit,
                package_id=package_id,
                alias=alias,
                to_version_id=version_id,
                expected_revision=expected_revision,
                moved_by=moved_by,
                at=_now(),
            )
            uow.commit()
        return {
            "package_id": entry.alias.package_id,
            "alias": entry.alias.alias.value,
            "version_id": entry.alias.version_id,
            "revision": entry.revision,
            "updated_at": entry.alias.updated_at,
            "updated_by": entry.alias.updated_by,
        }


__all__ = ["HarnessRegistryService"]
