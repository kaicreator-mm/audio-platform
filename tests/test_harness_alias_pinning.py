"""P0-05: resolve-once alias semantics, snapshot pinning and alias audit.

The executable specification of the L2 section 5 chain of custody:

    active alias -> resolve ONCE -> concrete HarnessVersion
                 -> latest compiled snapshot (hash verified) -> HarnessPin
                 -> AudioOperation / OperationEvidence

The scenario functions below are backend-neutral: they drive anything that
exposes ``unit_of_work()`` over the P0-03 ports.
``tests/test_harness_persistence_sqlite.py`` re-runs every scenario against
the SQLAlchemy store bound back to contract records, so the in-memory
registry and the SQL registry must satisfy the same pinning contract.

Invariants under test:

* an operation pins the concrete ``snapshot_id`` by value; alias movement,
  newer snapshots and lifecycle changes afterwards never reach a pin that
  was already handed out;
* verification reloads the pinned ``snapshot_id`` directly and never
  consults the alias again (resolve-once);
* only lifecycle-appropriate targets are resolvable/movable per alias kind
  (a DEPRECATED target is never resolvable);
* alias moves are CAS-guarded and audited; a losing move leaves no audit
  entry;
* concurrent resolve/move stays internally consistent (each pin's
  ``alias_revision`` matches the version it resolved).
"""

from __future__ import annotations

import threading
from typing import Any

import pytest
from audio_harness import contracts as hc
from audio_harness.aliasing import (
    AliasResolutionError,
    HarnessPin,
    MissingSnapshotError,
    PinVerificationError,
    UnknownAliasError,
    UnresolvableVersionError,
    move_alias,
    resolve_alias,
    verify_pinned_snapshot,
)
from audio_harness.persistence import (
    AliasConflictError,
    InMemoryAliasAuditLog,
    InMemoryHarnessRegistry,
)

UTC = "2026-09-11T12:00:00+00:00"
LATER = "2026-09-12T12:00:00+00:00"
EVEN_LATER = "2026-09-13T12:00:00+00:00"
PKG = "audio.source-inspection"


# --------------------------------------------------------------- builders


def a_package(package_id: str = PKG) -> hc.HarnessPackage:
    return hc.HarnessPackage(
        package_id=package_id,
        display_name="Source Inspection",
        description="Recording source quality inspection.",
        depends_on=(),
        created_at=UTC,
        updated_at=UTC,
    )


def a_version(
    version: str = "1.0.0",
    *,
    status: hc.LifecycleStatus = hc.LifecycleStatus.ACTIVE,
    package_id: str = PKG,
) -> hc.HarnessVersion:
    return hc.HarnessVersion(
        package_id=package_id,
        version=version,
        status=status,
        execution_mode=hc.ExecutionMode.ASSISTED,
        risk_level=hc.RiskLevel.LOW,
        primitive_ids=("audio.source-inspection.technique.headroom-check",),
        created_at=UTC,
        created_by="author",
    )


def a_snapshot(
    snapshot_id: str,
    version: str = "1.0.0",
    *,
    compiled_at: str = UTC,
    package_id: str = PKG,
) -> hc.HarnessSnapshot:
    resolved = hc.ResolvedPrimitive(
        primitive_id="audio.source-inspection.technique.headroom-check",
        kind=hc.PrimitiveKind.TECHNIQUE,
        name="Headroom check",
        authority=hc.Authority.SUGGESTION,
        risk_level=hc.RiskLevel.LOW,
        goal="Verify recording headroom before processing.",
    )
    return hc.HarnessSnapshot(
        snapshot_id=snapshot_id,
        package_id=package_id,
        version_id=f"{package_id}@{version}",
        compiler_version="audio-harness/0.1.0",
        compiled_at=compiled_at,
        primitives=(resolved,),
        rules=(),
        required_tools=(),
    )


def seed(
    registry: Any,
    *,
    versions: tuple[hc.HarnessVersion, ...],
    snapshots: tuple[hc.HarnessSnapshot, ...],
    alias: tuple[hc.AliasKind, str] = (hc.AliasKind.ACTIVE, f"{PKG}@1.0.0"),
) -> None:
    """Seed package + versions + snapshots + one alias (revision 1)."""
    with registry.unit_of_work() as uow:
        uow.packages.add(a_package())
        for version in versions:
            uow.versions.add(version)
        for snapshot in snapshots:
            uow.snapshots.add(snapshot)
        kind, target = alias
        uow.aliases.set(
            hc.HarnessAlias(
                package_id=PKG,
                alias=kind,
                version_id=target,
                updated_at=UTC,
                updated_by="release-manager",
            ),
            expected_revision=0,
        )
        uow.commit()


def active_release(registry: Any) -> None:
    """One ACTIVE version with its compiled snapshot behind the active alias."""
    seed(
        registry,
        versions=(a_version("1.0.0"),),
        snapshots=(a_snapshot("hsnap-1000000000000001"),),
    )


# ------------------------------------------------- shared backend-neutral
# scenarios (each receives a freshly-constructed registry)


def scenario_resolve_pins_concrete_snapshot(registry: Any) -> None:
    active_release(registry)

    with registry.unit_of_work() as uow:
        pin = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)

    assert isinstance(pin, HarnessPin)
    assert pin.package_id == PKG
    assert pin.alias == hc.AliasKind.ACTIVE
    assert pin.alias_revision == 1
    assert pin.version_id == f"{PKG}@1.0.0"
    assert pin.snapshot_id == "hsnap-1000000000000001"
    assert pin.content_hash
    assert pin.execution_mode == hc.ExecutionMode.ASSISTED
    assert pin.risk_level == hc.RiskLevel.LOW
    assert pin.resolved_at == LATER

    # acceptance: the snapshot ID flows into the operation evidence chain
    evidence = hc.OperationEvidence(
        operation_id="op-0001",
        trace_id="trace-0001",
        harness_snapshot_id=pin.snapshot_id,
        outcome=hc.EvidenceOutcome.COMPLETED,
        created_at=LATER,
        inputs=({"pinned_version": pin.version_id, "alias_revision": pin.alias_revision},),
    )
    assert evidence.harness_snapshot_id == pin.snapshot_id


def scenario_resolve_is_read_only(registry: Any) -> None:
    active_release(registry)

    with registry.unit_of_work() as uow:
        resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)
        # leaving the boundary without commit must not change anything

    with registry.unit_of_work() as uow:
        entry = uow.aliases.get(PKG, hc.AliasKind.ACTIVE)
        assert entry is not None
        assert entry.revision == 1
        assert entry.alias.version_id == f"{PKG}@1.0.0"


def scenario_unknown_alias_fails_closed(registry: Any) -> None:
    with registry.unit_of_work() as uow:
        with pytest.raises(UnknownAliasError):
            resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)


def scenario_missing_snapshot_fails_closed(registry: Any) -> None:
    seed(registry, versions=(a_version("1.0.0"),), snapshots=())

    with registry.unit_of_work() as uow:
        with pytest.raises(MissingSnapshotError):
            resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)


def scenario_alias_move_never_reaches_pinned_operation(registry: Any) -> None:
    audit = InMemoryAliasAuditLog()
    seed(
        registry,
        versions=(a_version("1.0.0"), a_version("2.0.0")),
        snapshots=(
            a_snapshot("hsnap-1000000000000001", "1.0.0"),
            a_snapshot("hsnap-2000000000000002", "2.0.0"),
        ),
    )

    with registry.unit_of_work() as uow:
        pinned_v1 = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)

    with registry.unit_of_work() as uow:
        move_alias(
            uow,
            audit,
            package_id=PKG,
            alias=hc.AliasKind.ACTIVE,
            to_version_id=f"{PKG}@2.0.0",
            expected_revision=1,
            moved_by="release-manager",
            at=EVEN_LATER,
        )
        uow.commit()

    # the already-handed-out pin still verifies to the OLD snapshot
    with registry.unit_of_work() as uow:
        snapshot = verify_pinned_snapshot(uow, pinned_v1)
    assert snapshot.snapshot_id == "hsnap-1000000000000001"
    assert snapshot.version_id == f"{PKG}@1.0.0"

    # a NEW resolve sees the moved alias
    with registry.unit_of_work() as uow:
        pinned_v2 = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=EVEN_LATER)
    assert pinned_v2.version_id == f"{PKG}@2.0.0"
    assert pinned_v2.snapshot_id == "hsnap-2000000000000002"
    assert pinned_v2.alias_revision == 2


def scenario_newer_snapshot_same_version_does_not_hijack_pin(registry: Any) -> None:
    seed(
        registry,
        versions=(a_version("1.0.0"),),
        snapshots=(a_snapshot("hsnap-1000000000000001", "1.0.0", compiled_at=UTC),),
    )

    with registry.unit_of_work() as uow:
        pin = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)

    # a recompilation lands for the SAME version
    with registry.unit_of_work() as uow:
        uow.snapshots.add(a_snapshot("hsnap-1000000000000009", "1.0.0", compiled_at=EVEN_LATER))
        uow.commit()

    # verification follows the pinned snapshot_id, never "latest"
    with registry.unit_of_work() as uow:
        assert verify_pinned_snapshot(uow, pin).snapshot_id == "hsnap-1000000000000001"
        # a fresh resolve picks up the newest compilation
        fresh = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=EVEN_LATER)
        assert fresh.snapshot_id == "hsnap-1000000000000009"
        assert fresh.alias_revision == 1


def scenario_pin_verification_failures(registry: Any) -> None:
    active_release(registry)

    with registry.unit_of_work() as uow:
        pin = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)

    missing = HarnessPin(
        package_id=pin.package_id,
        alias=pin.alias,
        alias_revision=pin.alias_revision,
        version_id=pin.version_id,
        snapshot_id="hsnap-ffffffffffffffff",
        content_hash=pin.content_hash,
        execution_mode=pin.execution_mode,
        risk_level=pin.risk_level,
        resolved_at=pin.resolved_at,
    )
    wrong_hash = HarnessPin(
        package_id=pin.package_id,
        alias=pin.alias,
        alias_revision=pin.alias_revision,
        version_id=pin.version_id,
        snapshot_id=pin.snapshot_id,
        content_hash="0" * 64,
        execution_mode=pin.execution_mode,
        risk_level=pin.risk_level,
        resolved_at=pin.resolved_at,
    )
    wrong_version = HarnessPin(
        package_id=pin.package_id,
        alias=pin.alias,
        alias_revision=pin.alias_revision,
        version_id=f"{PKG}@9.9.9",
        snapshot_id=pin.snapshot_id,
        content_hash=pin.content_hash,
        execution_mode=pin.execution_mode,
        risk_level=pin.risk_level,
        resolved_at=pin.resolved_at,
    )

    with registry.unit_of_work() as uow:
        with pytest.raises(MissingSnapshotError):
            verify_pinned_snapshot(uow, missing)
        with pytest.raises(PinVerificationError):
            verify_pinned_snapshot(uow, wrong_hash)
        with pytest.raises(PinVerificationError):
            verify_pinned_snapshot(uow, wrong_version)
        # the untouched pin still verifies
        assert verify_pinned_snapshot(uow, pin).snapshot_id == pin.snapshot_id


def scenario_deprecated_target_is_never_resolvable(registry: Any) -> None:
    seed(
        registry,
        versions=(a_version("1.0.0"),),
        snapshots=(a_snapshot("hsnap-1000000000000001"),),
    )
    with registry.unit_of_work() as uow:
        uow.versions.transition_status(
            f"{PKG}@1.0.0",
            to=hc.LifecycleStatus.DEPRECATED,
            at=LATER,
            expected_status=hc.LifecycleStatus.ACTIVE,
        )
        uow.commit()

    with registry.unit_of_work() as uow:
        with pytest.raises(UnresolvableVersionError):
            resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=EVEN_LATER)


LIFECYCLE_MATRIX: tuple[tuple[hc.AliasKind, hc.LifecycleStatus, bool], ...] = (
    (hc.AliasKind.ACTIVE, hc.LifecycleStatus.ACTIVE, True),
    (hc.AliasKind.ACTIVE, hc.LifecycleStatus.SHADOW, False),
    (hc.AliasKind.ACTIVE, hc.LifecycleStatus.DRAFT, False),
    (hc.AliasKind.SHADOW, hc.LifecycleStatus.SHADOW, True),
    (hc.AliasKind.SHADOW, hc.LifecycleStatus.ACTIVE, False),
    (hc.AliasKind.CANDIDATE, hc.LifecycleStatus.VALIDATED, True),
    (hc.AliasKind.CANDIDATE, hc.LifecycleStatus.REVIEWED, True),
    (hc.AliasKind.CANDIDATE, hc.LifecycleStatus.PROPOSED, True),
    (hc.AliasKind.CANDIDATE, hc.LifecycleStatus.ACTIVE, False),
    (hc.AliasKind.CANDIDATE, hc.LifecycleStatus.DEPRECATED, False),
)


def check_lifecycle_case(
    registry: Any,
    alias_kind: hc.AliasKind,
    version_status: hc.LifecycleStatus,
    resolvable: bool,
) -> None:
    """One lifecycle-matrix cell against a FRESH registry (ids would collide)."""
    seed(
        registry,
        versions=(a_version("1.0.0", status=version_status),),
        snapshots=(a_snapshot("hsnap-1000000000000001"),),
        alias=(alias_kind, f"{PKG}@1.0.0"),
    )

    with registry.unit_of_work() as uow:
        if resolvable:
            pin = resolve_alias(uow, package_id=PKG, alias=alias_kind, at=LATER)
            assert pin.version_id == f"{PKG}@1.0.0", (alias_kind, version_status)
        else:
            with pytest.raises(UnresolvableVersionError):
                resolve_alias(uow, package_id=PKG, alias=alias_kind, at=LATER)


def scenario_move_alias_rejects_unresolvable_target(registry: Any) -> None:
    audit = InMemoryAliasAuditLog()
    seed(
        registry,
        versions=(
            a_version("1.0.0"),
            a_version("0.9.0", status=hc.LifecycleStatus.DEPRECATED),
        ),
        snapshots=(a_snapshot("hsnap-1000000000000001"),),
    )

    with registry.unit_of_work() as uow:
        with pytest.raises(UnresolvableVersionError):
            move_alias(
                uow,
                audit,
                package_id=PKG,
                alias=hc.AliasKind.ACTIVE,
                to_version_id=f"{PKG}@0.9.0",
                expected_revision=1,
                moved_by="release-manager",
                at=LATER,
            )
        # the losing move left the alias and the audit untouched
        entry = uow.aliases.get(PKG, hc.AliasKind.ACTIVE)
        assert entry is not None and entry.alias.version_id == f"{PKG}@1.0.0"
    assert audit.list_for_alias(PKG, hc.AliasKind.ACTIVE) == ()


def scenario_move_alias_rejects_cross_package_target(registry: Any) -> None:
    audit = InMemoryAliasAuditLog()
    active_release(registry)

    with registry.unit_of_work() as uow:
        with pytest.raises(hc.ContractValidationError):
            move_alias(
                uow,
                audit,
                package_id=PKG,
                alias=hc.AliasKind.ACTIVE,
                to_version_id="audio.other@1.0.0",
                expected_revision=1,
                moved_by="release-manager",
                at=LATER,
            )


def scenario_move_alias_records_audit_chain(registry: Any) -> None:
    audit = InMemoryAliasAuditLog()
    seed(
        registry,
        versions=(a_version("1.0.0"), a_version("2.0.0"), a_version("3.0.0")),
        snapshots=(
            a_snapshot("hsnap-1000000000000001", "1.0.0"),
            a_snapshot("hsnap-2000000000000002", "2.0.0"),
            a_snapshot("hsnap-3000000000000003", "3.0.0"),
        ),
    )

    with registry.unit_of_work() as uow:
        move_alias(
            uow,
            audit,
            package_id=PKG,
            alias=hc.AliasKind.ACTIVE,
            to_version_id=f"{PKG}@2.0.0",
            expected_revision=1,
            moved_by="release-manager",
            at=LATER,
        )
        uow.commit()
    with registry.unit_of_work() as uow:
        with pytest.raises(AliasConflictError):
            move_alias(
                uow,
                audit,
                package_id=PKG,
                alias=hc.AliasKind.ACTIVE,
                to_version_id=f"{PKG}@3.0.0",
                expected_revision=1,  # stale: revision moved to 2 above
                moved_by="release-manager",
                at=EVEN_LATER,
            )
        uow.rollback()
    with registry.unit_of_work() as uow:
        move_alias(
            uow,
            audit,
            package_id=PKG,
            alias=hc.AliasKind.ACTIVE,
            to_version_id=f"{PKG}@3.0.0",
            expected_revision=2,
            moved_by="release-bot",
            at=EVEN_LATER,
        )
        uow.commit()

    entries = audit.list_for_alias(PKG, hc.AliasKind.ACTIVE)
    assert len(entries) == 2
    first, second = entries
    assert first.from_version_id == f"{PKG}@1.0.0"
    assert first.to_version_id == f"{PKG}@2.0.0"
    assert first.revision == 2
    assert first.updated_by == "release-manager"
    assert first.updated_at == LATER
    assert second.from_version_id == f"{PKG}@2.0.0"
    assert second.to_version_id == f"{PKG}@3.0.0"
    assert second.revision == 3
    # audit is scoped to (package, alias kind)
    assert audit.list_for_alias(PKG, hc.AliasKind.SHADOW) == ()
    assert audit.list_for_alias("audio.other", hc.AliasKind.ACTIVE) == ()


def scenario_alias_creation_is_audited_with_no_source(registry: Any) -> None:
    audit = InMemoryAliasAuditLog()
    with registry.unit_of_work() as uow:
        uow.packages.add(a_package())
        uow.versions.add(a_version("1.0.0", status=hc.LifecycleStatus.SHADOW))
        uow.snapshots.add(a_snapshot("hsnap-1000000000000001"))
        move_alias(
            uow,
            audit,
            package_id=PKG,
            alias=hc.AliasKind.SHADOW,
            to_version_id=f"{PKG}@1.0.0",
            expected_revision=0,
            moved_by="release-manager",
            at=LATER,
        )
        uow.commit()

    (entry,) = audit.list_for_alias(PKG, hc.AliasKind.SHADOW)
    assert entry.from_version_id is None
    assert entry.to_version_id == f"{PKG}@1.0.0"
    assert entry.revision == 1


SCENARIOS = (
    scenario_resolve_pins_concrete_snapshot,
    scenario_resolve_is_read_only,
    scenario_unknown_alias_fails_closed,
    scenario_missing_snapshot_fails_closed,
    scenario_alias_move_never_reaches_pinned_operation,
    scenario_newer_snapshot_same_version_does_not_hijack_pin,
    scenario_pin_verification_failures,
    scenario_deprecated_target_is_never_resolvable,
    scenario_move_alias_rejects_unresolvable_target,
    scenario_move_alias_rejects_cross_package_target,
    scenario_move_alias_records_audit_chain,
    scenario_alias_creation_is_audited_with_no_source,
)


# --------------------------------------------------- in-memory suite runs


@pytest.fixture
def registry() -> InMemoryHarnessRegistry:
    return InMemoryHarnessRegistry()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda fn: fn.__name__)
def test_in_memory_registry_satisfies_scenarios(
    registry: InMemoryHarnessRegistry, scenario: Any
) -> None:
    scenario(registry)


@pytest.mark.parametrize(("alias_kind", "version_status", "resolvable"), LIFECYCLE_MATRIX)
def test_in_memory_lifecycle_matrix(
    alias_kind: hc.AliasKind, version_status: hc.LifecycleStatus, resolvable: bool
) -> None:
    check_lifecycle_case(InMemoryHarnessRegistry(), alias_kind, version_status, resolvable)


# -------------------------------------------------------------- concurrency
# (in-memory adapter: thread-safe by construction, no external process)


def test_concurrent_moves_have_exactly_one_winner() -> None:
    registry = InMemoryHarnessRegistry()
    audit = InMemoryAliasAuditLog()
    seed(
        registry,
        versions=(a_version("1.0.0"), a_version("2.0.0")),
        snapshots=(
            a_snapshot("hsnap-1000000000000001", "1.0.0"),
            a_snapshot("hsnap-2000000000000002", "2.0.0"),
        ),
    )

    workers = 8
    barrier = threading.Barrier(workers)
    outcomes: list[str] = []
    lock = threading.Lock()

    def contender(index: int) -> None:
        barrier.wait()
        try:
            with registry.unit_of_work() as uow:
                move_alias(
                    uow,
                    audit,
                    package_id=PKG,
                    alias=hc.AliasKind.ACTIVE,
                    to_version_id=f"{PKG}@2.0.0",
                    expected_revision=1,
                    moved_by=f"worker-{index}",
                    at=LATER,
                )
                uow.commit()
            result = "won"
        except AliasConflictError:
            result = "lost"
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=contender, args=(i,)) for i in range(workers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert outcomes.count("won") == 1
    assert outcomes.count("lost") == workers - 1
    assert len(audit.list_for_alias(PKG, hc.AliasKind.ACTIVE)) == 1
    with registry.unit_of_work() as uow:
        entry = uow.aliases.get(PKG, hc.AliasKind.ACTIVE)
    assert entry is not None and entry.revision == 2


def test_concurrent_resolve_stays_internally_consistent() -> None:
    registry = InMemoryHarnessRegistry()
    audit = InMemoryAliasAuditLog()
    seed(
        registry,
        versions=(a_version("1.0.0"), a_version("2.0.0")),
        snapshots=(
            a_snapshot("hsnap-1000000000000001", "1.0.0"),
            a_snapshot("hsnap-2000000000000002", "2.0.0"),
        ),
    )

    resolver_count = 6
    rounds = 50
    pins: list[HarnessPin] = []
    collect_lock = threading.Lock()
    start = threading.Barrier(resolver_count + 1)

    def resolver() -> None:
        start.wait()
        local: list[HarnessPin] = []
        for _ in range(rounds):
            with registry.unit_of_work() as uow:
                local.append(
                    resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=LATER)
                )
        with collect_lock:
            pins.extend(local)

    def mover() -> None:
        start.wait()
        with registry.unit_of_work() as uow:
            move_alias(
                uow,
                audit,
                package_id=PKG,
                alias=hc.AliasKind.ACTIVE,
                to_version_id=f"{PKG}@2.0.0",
                expected_revision=1,
                moved_by="release-manager",
                at=LATER,
            )
            uow.commit()

    threads = [threading.Thread(target=resolver) for _ in range(resolver_count)]
    threads.append(threading.Thread(target=mover))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    by_revision: dict[int, str] = {1: f"{PKG}@1.0.0", 2: f"{PKG}@2.0.0"}
    assert pins
    for pin in pins:
        # every pin paired the revision it observed with the version that
        # revision pointed at -- no torn reads
        assert pin.version_id == by_revision[pin.alias_revision]
    # and every handed-out pin still verifies after the move landed
    with registry.unit_of_work() as uow:
        for pin in pins:
            assert verify_pinned_snapshot(uow, pin).snapshot_id == pin.snapshot_id


# ------------------------------------------------------------- record rules


def test_harness_pin_validates_its_own_fields() -> None:
    base = dict(
        package_id=PKG,
        alias=hc.AliasKind.ACTIVE,
        alias_revision=1,
        version_id=f"{PKG}@1.0.0",
        snapshot_id="hsnap-1000000000000001",
        content_hash="a" * 64,
        execution_mode=hc.ExecutionMode.ASSISTED,
        risk_level=hc.RiskLevel.LOW,
        resolved_at=LATER,
    )
    HarnessPin(**base)  # type: ignore[arg-type]
    bad: dict[str, Any] = {**base, "alias_revision": 0}
    with pytest.raises(hc.ContractValidationError):
        HarnessPin(**bad)  # type: ignore[arg-type]
    bad = {**base, "content_hash": "not-a-hash"}
    with pytest.raises(hc.ContractValidationError):
        HarnessPin(**bad)  # type: ignore[arg-type]
    bad = {**base, "version_id": "audio.other@1.0.0"}
    with pytest.raises(hc.ContractValidationError):
        HarnessPin(**bad)  # type: ignore[arg-type]
    bad = {**base, "resolved_at": "yesterday"}
    with pytest.raises(hc.ContractValidationError):
        HarnessPin(**bad)  # type: ignore[arg-type]


def test_resolution_error_taxonomy() -> None:
    assert issubclass(UnknownAliasError, AliasResolutionError)
    assert issubclass(UnresolvableVersionError, AliasResolutionError)
    assert issubclass(MissingSnapshotError, AliasResolutionError)
    assert issubclass(PinVerificationError, AliasResolutionError)
