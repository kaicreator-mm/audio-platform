"""P0-03: Harness registry persistence ports and the in-memory adapter.

The scenario functions below are the executable specification of the Harness
registry semantics (see ``audio_harness.persistence.ports``). They are shared:
``tests/test_harness_persistence_sqlite.py`` re-runs every scenario against
the SQLAlchemy store bound back to contract records through the frozen
payload codec, so both backends must satisfy the same contract.

Registry-side invariants under test:

* idempotent identical-content writes; ``DuplicateRecordError`` on content
  conflicts for the immutable identities (version, snapshot, snapshot hash);
* immutable ``HarnessVersion`` identity: only ``status``/``updated_at`` can
  move, via a CAS transition along the frozen lifecycle edges;
* alias moves are compare-and-set on the registry-side ``revision`` token
  (0 = absent); a stale token loses deterministically;
* snapshots are write-once and must verify their own content hash;
* the unit of work commits or rolls back atomically; nesting is rejected.
"""

from __future__ import annotations

import dataclasses
import threading
from typing import Any

import pytest
from audio_harness import contracts as hc
from audio_harness.persistence import (
    AliasConflictError,
    DuplicateRecordError,
    InMemoryHarnessRegistry,
    NestedRegistryUnitOfWorkError,
    SnapshotIntegrityError,
    VersionTransitionConflictError,
)

UTC = "2026-09-11T12:00:00+00:00"
LATER = "2026-09-12T12:00:00+00:00"


# --------------------------------------------------------------- builders


def a_package(package_id: str = "audio.source-inspection") -> hc.HarnessPackage:
    return hc.HarnessPackage(
        package_id=package_id,
        display_name="Source Inspection",
        description="Recording source quality inspection.",
        depends_on=(),
        created_at=UTC,
        updated_at=UTC,
    )


def a_version(
    package_id: str = "audio.source-inspection", version: str = "0.1.0", **overrides: object
) -> hc.HarnessVersion:
    fields: dict[str, object] = {
        "package_id": package_id,
        "version": version,
        "status": hc.LifecycleStatus.PROPOSED,
        "execution_mode": hc.ExecutionMode.ASSISTED,
        "risk_level": hc.RiskLevel.LOW,
        "primitive_ids": ("audio.source-inspection.technique.headroom-check",),
        "created_at": UTC,
        "created_by": "author",
    }
    fields.update(overrides)
    return hc.HarnessVersion(**fields)  # type: ignore[arg-type]


def an_alias(
    package_id: str = "audio.source-inspection",
    version_id: str = "audio.source-inspection@0.1.0",
    alias: hc.AliasKind = hc.AliasKind.ACTIVE,
) -> hc.HarnessAlias:
    return hc.HarnessAlias(
        package_id=package_id,
        alias=alias,
        version_id=version_id,
        updated_at=UTC,
        updated_by="release-manager",
    )


def a_snapshot(
    snapshot_id: str = "hsnap-0f61ea2c5b3d4e7a", **overrides: object
) -> hc.HarnessSnapshot:
    resolved = hc.ResolvedPrimitive(
        primitive_id="audio.source-inspection.technique.headroom-check",
        kind=hc.PrimitiveKind.TECHNIQUE,
        name="Headroom check",
        authority=hc.Authority.SUGGESTION,
        risk_level=hc.RiskLevel.LOW,
        goal="Verify recording headroom before processing.",
    )
    fields: dict[str, object] = {
        "snapshot_id": snapshot_id,
        "package_id": "audio.source-inspection",
        "version_id": "audio.source-inspection@0.1.0",
        "compiler_version": "audio-harness/0.1.0",
        "compiled_at": UTC,
        "primitives": (resolved,),
        "rules": (),
        "required_tools": (),
    }
    fields.update(overrides)
    return hc.HarnessSnapshot(**fields)  # type: ignore[arg-type]


def seed_release(registry: Any) -> None:
    """Seed one package and one version through the registry UoW."""
    with registry.unit_of_work() as uow:
        uow.packages.add(a_package())
        uow.versions.add(a_version())
        uow.commit()


# ------------------------------------------------- shared conformance scenarios
# Each scenario receives a freshly-constructed registry (anything exposing
# ``unit_of_work()``) and drives one invariant end to end.


def scenario_package_roundtrip(registry: Any) -> None:
    with registry.unit_of_work() as uow:
        added = uow.packages.add(a_package())
        assert added == a_package()
        # identical content is idempotent
        assert uow.packages.add(a_package()) == added
        uow.commit()
    with registry.unit_of_work() as uow:
        assert uow.packages.get("audio.source-inspection") == a_package()
        assert uow.packages.get("audio.missing") is None
        assert uow.packages.list() == (a_package(),)
        # same identity with different content is rejected
        renamed = dataclasses.replace(a_package(), display_name="Renamed")
        with pytest.raises(DuplicateRecordError):
            uow.packages.add(renamed)
        uow.rollback()


def scenario_version_identity_is_immutable(registry: Any) -> None:
    seed_release(registry)
    with registry.unit_of_work() as uow:
        stored = uow.versions.get("audio.source-inspection@0.1.0")
        assert stored == a_version()
        assert stored is not None and stored.version_id == "audio.source-inspection@0.1.0"
        assert uow.versions.list_for_package("audio.source-inspection") == (a_version(),)
        assert uow.versions.list_for_package("audio.missing") == ()
        # identical re-registration is idempotent...
        assert uow.versions.add(a_version()) == stored
        # ...any content change under the same identity is rejected
        with pytest.raises(DuplicateRecordError):
            uow.versions.add(a_version(risk_level=hc.RiskLevel.HIGH))
        uow.commit()


def scenario_version_transition_guard(registry: Any) -> None:
    seed_release(registry)
    at = LATER
    with registry.unit_of_work() as uow:
        # CAS on a stale expected_status loses
        with pytest.raises(VersionTransitionConflictError):
            uow.versions.transition_status(
                "audio.source-inspection@0.1.0",
                to=hc.LifecycleStatus.REVIEWED,
                at=at,
                expected_status=hc.LifecycleStatus.DRAFT,
            )
        # illegal lifecycle jump is a contract violation
        with pytest.raises(hc.LifecycleViolation):
            uow.versions.transition_status(
                "audio.source-inspection@0.1.0",
                to=hc.LifecycleStatus.ACTIVE,
                at=at,
                expected_status=hc.LifecycleStatus.PROPOSED,
            )
        moved = uow.versions.transition_status(
            "audio.source-inspection@0.1.0",
            to=hc.LifecycleStatus.REVIEWED,
            at=at,
            expected_status=hc.LifecycleStatus.PROPOSED,
        )
        assert moved.status is hc.LifecycleStatus.REVIEWED
        assert moved.updated_at == at
        # identity fields never move (A04)
        assert (moved.package_id, moved.version, moved.created_at, moved.created_by) == (
            a_version().package_id,
            a_version().version,
            a_version().created_at,
            a_version().created_by,
        )
        assert moved.primitive_ids == a_version().primitive_ids
        uow.commit()
    with registry.unit_of_work() as uow:
        assert uow.versions.get("audio.source-inspection@0.1.0") is not None
        stored = uow.versions.get("audio.source-inspection@0.1.0")
        assert stored is not None and stored.status is hc.LifecycleStatus.REVIEWED
    with pytest.raises(KeyError):
        with registry.unit_of_work() as uow:
            uow.versions.transition_status(
                "audio.missing@9.9.9",
                to=hc.LifecycleStatus.REVIEWED,
                at=at,
                expected_status=hc.LifecycleStatus.PROPOSED,
            )


def scenario_alias_concurrency_guard(registry: Any) -> None:
    seed_release(registry)
    with registry.unit_of_work() as uow:
        # creation CAS: revision 0 means "absent"; a stale non-zero loses
        with pytest.raises(AliasConflictError):
            uow.aliases.set(an_alias(), expected_revision=3)
        entry = uow.aliases.set(an_alias(), expected_revision=0)
        assert entry.revision == 1
        assert entry.alias == an_alias()
        uow.commit()
    with registry.unit_of_work() as uow:
        current = uow.aliases.get("audio.source-inspection", hc.AliasKind.ACTIVE)
        assert current is not None and current.revision == 1
        # a second release to move the alias to
        uow.versions.add(a_version(version="0.2.0"))
        # move with the current revision wins...
        moved = uow.aliases.set(
            an_alias(version_id="audio.source-inspection@0.2.0"),
            expected_revision=current.revision,
        )
        assert moved.revision == 2
        uow.commit()
    with registry.unit_of_work() as uow:
        # ...a stale revision from a concurrent reader loses deterministically
        with pytest.raises(AliasConflictError):
            uow.aliases.set(
                an_alias(version_id="audio.source-inspection@0.1.0"),
                expected_revision=1,
            )
        listed = uow.aliases.list_for_package("audio.source-inspection")
        assert [e.alias.version_id for e in listed] == ["audio.source-inspection@0.2.0"]
        uow.rollback()
    # alias targets must exist (aliases cannot point into the void)
    with pytest.raises(KeyError):
        with registry.unit_of_work() as uow:
            uow.aliases.set(
                an_alias(version_id="audio.source-inspection@9.9.9"),
                expected_revision=1,
            )


def scenario_snapshot_write_once(registry: Any) -> None:
    seed_release(registry)
    with registry.unit_of_work() as uow:
        snapshot = a_snapshot()
        stored = uow.snapshots.add(snapshot)
        assert stored == snapshot
        assert stored.verify_integrity()
        assert uow.snapshots.get(snapshot.snapshot_id) == snapshot
        assert uow.snapshots.get_for_version("audio.source-inspection@0.1.0") == snapshot
        # identical re-add is idempotent; changed content under the same id is
        # not (a fresh build re-hashes the changed payload)
        assert uow.snapshots.add(snapshot) == snapshot
        with pytest.raises(DuplicateRecordError):
            uow.snapshots.add(a_snapshot(compiled_at=LATER))
        # a snapshot that fails its own hash is never stored
        tampered = dataclasses.replace(snapshot)
        object.__setattr__(tampered, "content_hash", "f" * 64)
        with pytest.raises(SnapshotIntegrityError):
            uow.snapshots.add(tampered)
        uow.commit()
    # a second compilation of the same version is a NEW identity and stored
    # beside the first; get_for_version resolves the latest compilation
    with registry.unit_of_work() as uow:
        newer = a_snapshot(snapshot_id="hsnap-aaaabbbbccccdddd", compiled_at=LATER)
        uow.snapshots.add(newer)
        uow.commit()
    with registry.unit_of_work() as uow:
        assert uow.snapshots.get("hsnap-0f61ea2c5b3d4e7a") is not None
        assert uow.snapshots.get_for_version("audio.source-inspection@0.1.0") == newer


def scenario_uow_commit_rollback(registry: Any) -> None:
    seed_release(registry)
    with registry.unit_of_work() as uow:
        uow.packages.add(a_package(package_id="audio.mixing"))
        uow.versions.add(a_version(package_id="audio.mixing", version="0.2.0"))
        uow.rollback()
    with registry.unit_of_work() as uow:
        assert uow.versions.get("audio.mixing@0.2.0") is None
    with registry.unit_of_work() as uow:
        uow.packages.add(a_package(package_id="audio.mixing"))
        uow.versions.add(a_version(package_id="audio.mixing", version="0.2.0"))
        uow.commit()
    with registry.unit_of_work() as uow:
        assert uow.versions.get("audio.mixing@0.2.0") is not None
    # an exception inside the boundary rolls back
    with pytest.raises(RuntimeError, match="forced"):
        with registry.unit_of_work() as uow:
            uow.packages.add(a_package(package_id="audio.mastering"))
            uow.versions.add(a_version(package_id="audio.mastering", version="0.3.0"))
            raise RuntimeError("forced failure")
    with registry.unit_of_work() as uow:
        assert uow.versions.get("audio.mastering@0.3.0") is None


# ------------------------------------------------------------- pytest wiring

SCENARIOS = [
    scenario_package_roundtrip,
    scenario_version_identity_is_immutable,
    scenario_version_transition_guard,
    scenario_alias_concurrency_guard,
    scenario_snapshot_write_once,
    scenario_uow_commit_rollback,
]


@pytest.fixture
def registry() -> InMemoryHarnessRegistry:
    return InMemoryHarnessRegistry()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda fn: fn.__name__)
def test_in_memory_registry_satisfies_scenarios(
    registry: InMemoryHarnessRegistry, scenario: Any
) -> None:
    scenario(registry)


# ------------------------------------------------------- in-memory specifics


def test_in_memory_registry_is_thread_isolated(tmp_path: Any) -> None:
    """Two threads driving separate UoWs cannot observe each other's writes."""
    registry = InMemoryHarnessRegistry()
    seed_release(registry)
    a_entered = threading.Event()
    b_entered = threading.Event()
    a_rolled_back = threading.Event()
    errors: list[BaseException] = []
    results: dict[str, Any] = {}

    def thread_a() -> None:
        try:
            with registry.unit_of_work() as uow:
                a_entered.set()
                assert b_entered.wait(timeout=15)
                uow.packages.add(a_package(package_id="audio.threada"))
                uow.versions.add(a_version(package_id="audio.threada", version="1.0.0"))
                uow.rollback()
            a_rolled_back.set()
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    def thread_b() -> None:
        try:
            assert a_entered.wait(timeout=15)
            with registry.unit_of_work() as uow:
                b_entered.set()
                assert a_rolled_back.wait(timeout=15)
                uow.packages.add(a_package(package_id="audio.threadb"))
                uow.versions.add(a_version(package_id="audio.threadb", version="1.0.0"))
                uow.commit()
            results["b"] = True
        except BaseException as exc:  # pragma: no cover - assertion surface
            errors.append(exc)

    a = threading.Thread(target=thread_a, name="registry-a")
    b = threading.Thread(target=thread_b, name="registry-b")
    a.start()
    b.start()
    a.join(timeout=30)
    b.join(timeout=30)
    assert not errors, errors
    with registry.unit_of_work() as uow:
        assert uow.versions.get("audio.threada@1.0.0") is None
        assert uow.versions.get("audio.threadb@1.0.0") is not None
        assert results.get("b") is True


def test_in_memory_nested_unit_of_work_is_rejected() -> None:
    registry = InMemoryHarnessRegistry()
    with registry.unit_of_work():
        with pytest.raises(NestedRegistryUnitOfWorkError):
            with registry.unit_of_work():
                pass  # pragma: no cover - never entered


def test_in_memory_alias_move_keeps_recorded_snapshot_entry_shape() -> None:
    """AliasEntry is registry state: the contract record never carries it."""
    registry = InMemoryHarnessRegistry()
    seed_release(registry)
    with registry.unit_of_work() as uow:
        entry = uow.aliases.set(an_alias(), expected_revision=0)
        assert isinstance(entry.alias, hc.HarnessAlias)
        assert hc.to_payload(entry.alias) == hc.to_payload(an_alias())
        assert "revision" not in hc.to_payload(entry.alias)
        uow.commit()
