"""P0-03: the SQLAlchemy Harness registry store (SQLite profile, deterministic).

Runs every shared registry conformance scenario from
``tests/test_harness_persistence_ports.py`` against the ops-api SQLAlchemy
store. The store speaks canonical payload mappings and cannot import
``audio_harness`` (ops-api dependency boundary), so the scenarios drive it
through ``_BoundRegistry``: the thin adapter a contracts-owning application
module places over the store. It binds rows back to frozen records with
``hc.from_payload``, translates the store's stable error codes onto the port
error taxonomy, and verifies snapshot integrity on write (recomputing the
hash is a contracts-owning concern; the store persists opaque content).

Also covered here: schema constraints/indexes on the store's own metadata,
payload-level store validation, unit-of-work connection isolation, and the
registry read models.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest
import sqlalchemy as sa
import test_harness_persistence_ports as scenarios_mod
from audio_harness import contracts as hc
from audio_harness.persistence import (
    AliasConflictError,
    AliasEntry,
    DuplicateRecordError,
    SnapshotIntegrityError,
    VersionTransitionConflictError,
)
from audio_platform_ops_api.persistence import (
    HarnessRegistryStore,
    HarnessRegistryUnitOfWork,
    NestedHarnessUnitOfWorkError,
    alias_resolution_view,
    package_registry_view,
    version_snapshot_pin_view,
)
from sqlalchemy import MetaData, Table, insert
from sqlalchemy.exc import IntegrityError
from test_harness_alias_pinning import (
    LIFECYCLE_MATRIX,
    check_lifecycle_case,
)
from test_harness_alias_pinning import (
    SCENARIOS as ALIASING_SCENARIOS,
)
from test_harness_persistence_ports import SCENARIOS

# --------------------------------------------------------------- binding

_ERROR_TRANSLATION: dict[str, type[BaseException]] = {
    "duplicate_record": DuplicateRecordError,
    "alias_revision_conflict": AliasConflictError,
    "version_status_conflict": VersionTransitionConflictError,
    "snapshot_integrity": SnapshotIntegrityError,
}


def _translate(exc: RuntimeError) -> BaseException:
    """Map the store's stable error codes onto the port error taxonomy."""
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
    payload = {
        "schema": hc.SCHEMA_PACKAGE,
        "package_id": row["package_id"],
        "display_name": row["display_name"],
        "description": row["description"],
        "depends_on": list(row["depends_on"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    return hc.from_payload(hc.HarnessPackage, payload)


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


class _BoundPackages:
    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def add(self, package: hc.HarnessPackage) -> hc.HarnessPackage:
        return _bind_package(_guard(self._inner.add)(hc.to_payload(package)))

    def get(self, package_id: str) -> hc.HarnessPackage | None:
        row = self._inner.get(package_id)
        return _bind_package(row) if row is not None else None

    def list(self) -> tuple[hc.HarnessPackage, ...]:
        return tuple(_bind_package(row) for row in self._inner.list())


class _BoundVersions:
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


class _BoundAliases:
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


class _BoundSnapshots:
    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def add(self, snapshot: hc.HarnessSnapshot) -> hc.HarnessSnapshot:
        # The adapter owns the contracts, so it owns integrity verification:
        # a snapshot that fails its own content hash never reaches storage.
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


class _BoundUow:
    def __init__(self, store_uow: Any) -> None:
        self._uow = store_uow

    def __enter__(self) -> _BoundUow:
        self._uow.__enter__()
        return self

    @property
    def packages(self) -> _BoundPackages:
        return _BoundPackages(self._uow.packages)

    @property
    def versions(self) -> _BoundVersions:
        return _BoundVersions(self._uow.versions)

    @property
    def aliases(self) -> _BoundAliases:
        return _BoundAliases(self._uow.aliases)

    @property
    def snapshots(self) -> _BoundSnapshots:
        return _BoundSnapshots(self._uow.snapshots)

    def commit(self) -> None:
        self._uow.commit()

    def rollback(self) -> None:
        self._uow.rollback()

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self._uow.__exit__(exc_type, exc_value, traceback)


class _BoundRegistry:
    """The registry ports bound to the SQLAlchemy store via the codec."""

    def __init__(self, store: HarnessRegistryStore) -> None:
        self.store = store

    def unit_of_work(self) -> _BoundUow:
        return _BoundUow(self.store.unit_of_work())


# ------------------------------------------------------------- fixtures


@pytest.fixture
def store(tmp_path: Any) -> Any:
    database_url = f"sqlite:///{tmp_path / 'harness_registry.db'}"
    registry_store = HarnessRegistryStore(database_url)
    registry_store.create_schema()
    yield registry_store
    registry_store._engine.dispose()


@pytest.fixture
def registry(store: Any) -> _BoundRegistry:
    return _BoundRegistry(store)


# ------------------------------------------------- shared conformance


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda fn: fn.__name__)
def test_sqlite_store_satisfies_scenarios(registry: _BoundRegistry, scenario: Any) -> None:
    scenario(registry)


# ------------------------------------------------------- store specifics


def test_store_unit_of_work_rejects_nesting_and_restores_engine(store: Any) -> None:
    real_engine = store._engine
    assert store.engine is real_engine
    with pytest.raises(NestedHarnessUnitOfWorkError):
        with store.unit_of_work():
            with store.unit_of_work():  # pragma: no cover - never entered
                pass
    with store.unit_of_work() as uow:
        assert isinstance(uow, HarnessRegistryUnitOfWork)
        assert store.engine is not real_engine
        uow.rollback()
    assert store.engine is real_engine


def test_store_rejects_bad_payload_and_vocabulary(store: Any) -> None:
    with store.unit_of_work() as uow:
        uow.packages.add(
            {
                "package_id": "audio.source-inspection",
                "display_name": "Source Inspection",
                "description": "d",
                "depends_on": [],
                "created_at": "2026-09-11T12:00:00+00:00",
                "updated_at": "2026-09-11T12:00:00+00:00",
            }
        )
        uow.versions.add(
            {
                "package_id": "audio.source-inspection",
                "version": "0.1.0",
                "status": "proposed",
                "execution_mode": "assisted",
                "risk_level": "low",
                "primitive_ids": ["audio.source-inspection.technique.headroom-check"],
                "created_at": "2026-09-11T12:00:00+00:00",
                "created_by": "author",
            }
        )
        uow.commit()
    # lifecycle vocabulary is enforced at the boundary
    with pytest.raises(ValueError, match="status"):
        store.transition_version_status(
            "audio.source-inspection@0.1.0",
            to_status="chaos",
            at="2026-09-12T12:00:00+00:00",
            expected_status="proposed",
        )
    # a snapshot payload must carry the frozen schema identity
    with pytest.raises(ValueError, match="schema identity"):
        store.create_snapshot(
            {"schema": "apx.harness.snapshot/v9", "snapshot_id": "s"},
            snapshot_id="s",
            package_id="audio.source-inspection",
            version_id="audio.source-inspection@0.1.0",
            compiler_version="c",
            compiled_at="2026-09-11T12:00:00+00:00",
            content_hash="a" * 64,
        )


def test_store_schema_carries_constraints_and_indexes(store: Any) -> None:
    """版本/alias/snapshot 有约束和索引 (acceptance criterion)."""
    inspector = sa.inspect(store.engine)
    table_names = set(inspector.get_table_names())
    assert {
        "harness_packages",
        "harness_versions",
        "harness_aliases",
        "harness_snapshots",
    } <= table_names

    fk_aliases = {
        fk["name"]: (tuple(fk["constrained_columns"]), tuple(fk["referred_columns"]))
        for fk in inspector.get_foreign_keys("harness_aliases")
    }
    assert fk_aliases["fk_harness_aliases_version"] == (
        ("package_id", "version_id"),
        ("package_id", "version_id"),
    )
    fk_snapshots = {
        fk["name"]: tuple(fk["constrained_columns"])
        for fk in inspector.get_foreign_keys("harness_snapshots")
    }
    assert fk_snapshots["fk_harness_snapshots_version"] == ("package_id", "version_id")

    version_unicodes = {
        constraint["name"] for constraint in inspector.get_unique_constraints("harness_versions")
    }
    assert {"uq_harness_versions_package_version", "uq_harness_versions_package_version_id"} <= (
        version_unicodes
    )
    alias_checks = {check["name"] for check in inspector.get_check_constraints("harness_aliases")}
    assert {"ck_harness_aliases_alias", "ck_harness_aliases_revision_nonneg"} <= alias_checks
    snapshot_indexes = {index["name"] for index in inspector.get_indexes("harness_snapshots")}
    assert "ix_harness_snapshots_version" in snapshot_indexes


def test_composite_foreign_key_blocks_cross_package_alias(store: Any) -> None:
    """别名不能跨包 (composite FK makes it structurally impossible)."""
    with store.unit_of_work() as uow:
        uow.packages.add(
            {
                "package_id": "audio.mastering",
                "display_name": "Mastering",
                "description": "d",
                "depends_on": [],
                "created_at": "2026-09-11T12:00:00+00:00",
                "updated_at": "2026-09-11T12:00:00+00:00",
            }
        )
        uow.packages.add(
            {
                "package_id": "audio.mixing",
                "display_name": "Mixing",
                "description": "d",
                "depends_on": [],
                "created_at": "2026-09-11T12:00:00+00:00",
                "updated_at": "2026-09-11T12:00:00+00:00",
            }
        )
        uow.versions.add(
            {
                "package_id": "audio.mixing",
                "version": "0.1.0",
                "status": "proposed",
                "execution_mode": "assisted",
                "risk_level": "low",
                "primitive_ids": ["audio.mixing.technique.headroom"],
                "created_at": "2026-09-11T12:00:00+00:00",
                "created_by": "author",
            }
        )
        uow.commit()
    metadata = MetaData()
    aliases = Table("harness_aliases", metadata, autoload_with=store.engine)
    with pytest.raises(IntegrityError):
        with store.engine.begin() as conn:
            conn.execute(
                insert(aliases).values(
                    package_id="audio.mastering",
                    alias="active",
                    version_id="audio.mixing@0.1.0",
                    revision=1,
                    updated_at="2026-09-11T12:00:00+00:00",
                    updated_by="attacker",
                )
            )


# ------------------------------------------------------------- read models


def test_read_models_bulk_queries(store: Any) -> None:
    _seed_two_packages(store)
    with store.engine.connect() as conn:
        resolved = alias_resolution_view(
            conn,
            aliases=store.harness_aliases,
            versions=store.harness_versions,
            package_id="audio.source-inspection",
            alias="active",
        )
        assert resolved is not None
        assert resolved["version_id"] == "audio.source-inspection@0.1.0"
        assert resolved["status"] == "proposed"
        assert resolved["revision"] == 1
        assert (
            alias_resolution_view(
                conn,
                aliases=store.harness_aliases,
                versions=store.harness_versions,
                package_id="audio.source-inspection",
                alias="shadow",
            )
            is None
        )

        view = package_registry_view(
            conn,
            packages=store.harness_packages,
            versions=store.harness_versions,
            aliases=store.harness_aliases,
        )
        assert [entry["package"]["package_id"] for entry in view] == [
            "audio.source-inspection",
            "audio.mixing",
        ]
        source = next(e for e in view if e["package"]["package_id"] == "audio.source-inspection")
        assert len(source["versions"]) == 1
        assert source["aliases"][0]["alias"] == "active"
        assert source["versions"][0]["primitive_ids"] == [
            "audio.source-inspection.technique.headroom-check"
        ]

        pins = version_snapshot_pin_view(
            conn,
            snapshots=store.harness_snapshots,
            version_ids=["audio.source-inspection@0.1.0"],
        )
        assert set(pins) == {"audio.source-inspection@0.1.0"}
        assert pins["audio.source-inspection@0.1.0"]["snapshot_id"] == "hsnap-seed-0001"


def _seed_two_packages(store: Any) -> dict[str, Any]:
    stamp = "2026-09-11T12:00:00+00:00"
    later = "2026-09-12T12:00:00+00:00"
    with store.unit_of_work() as uow:
        uow.packages.add(
            {
                "package_id": "audio.source-inspection",
                "display_name": "Source Inspection",
                "description": "d",
                "depends_on": [],
                "created_at": stamp,
                "updated_at": stamp,
            }
        )
        uow.versions.add(
            {
                "package_id": "audio.source-inspection",
                "version": "0.1.0",
                "status": "proposed",
                "execution_mode": "assisted",
                "risk_level": "low",
                "primitive_ids": ["audio.source-inspection.technique.headroom-check"],
                "created_at": stamp,
                "created_by": "author",
            }
        )
        uow.aliases.set(
            {
                "package_id": "audio.source-inspection",
                "alias": "active",
                "version_id": "audio.source-inspection@0.1.0",
                "updated_at": stamp,
                "updated_by": "release-manager",
            },
            expected_revision=0,
        )
        snapshot_payload = {
            "schema": "apx.harness.snapshot/v1",
            "snapshot_id": "hsnap-seed-0001",
            "package_id": "audio.source-inspection",
            "version_id": "audio.source-inspection@0.1.0",
            "compiler_version": "audio-harness/0.1.0",
            "compiled_at": stamp,
            "primitives": [],
            "rules": [],
            "required_tools": [],
            "provenance_refs": [],
            "content_hash": "b" * 64,
        }
        uow.snapshots.add(snapshot_payload)
        uow.packages.add(
            {
                "package_id": "audio.mixing",
                "display_name": "Mixing",
                "description": "d",
                "depends_on": [],
                "created_at": later,
                "updated_at": later,
            }
        )
        uow.commit()
    return {
        "snapshot_id": "hsnap-seed-0001",
        "primitive_ids": ["audio.source-inspection.technique.headroom-check"],
    }


def test_scenario_module_matches_ports_suite() -> None:
    """Guard: the shared scenarios really are the ports suite."""
    assert scenarios_mod.SCENARIOS is SCENARIOS


# ------------------------------------------- P0-05 alias pinning scenarios


@pytest.mark.parametrize("scenario", ALIASING_SCENARIOS, ids=lambda fn: fn.__name__)
def test_sqlite_store_satisfies_alias_pinning_scenarios(
    registry: _BoundRegistry, scenario: Any
) -> None:
    """The resolve-once/pinning use cases run unchanged over the SQL ports."""
    scenario(registry)


@pytest.mark.parametrize(
    ("alias_kind", "version_status", "resolvable"),
    LIFECYCLE_MATRIX,
)
def test_sqlite_lifecycle_matrix(
    registry: _BoundRegistry,
    alias_kind: Any,
    version_status: Any,
    resolvable: bool,
) -> None:
    check_lifecycle_case(registry, alias_kind, version_status, resolvable)
