"""P0-14: Harness replay foundation -- deterministic baseline vs candidate diffing.

Replay re-executes the P0-06 evaluator over the SAME canonical case inputs
under two pinned snapshots (baseline + candidate) and diffs the outcomes at
DECISION level. Invariants frozen here:

* reproducibility -- same pins + same cases always produce a byte-identical
  report (no wall-clock drift inside the report; snapshot metadata such as
  ``compiled_at`` comes from the pinned content and is stable);
* version pin -- replay loads snapshots by ``HarnessPin.snapshot_id`` through
  ``verify_pinned_snapshot`` (content hash re-verified); alias movement and
  newer compilations of the same version never reach a replay, and a missing
  or tampered snapshot fails closed instead of replaying against "latest";
* dry run -- replay mutates nothing in the registry and produces no
  production asset (no object store, no second rule evaluator);
* seeded regression detection -- a candidate that changes a decision, adds a
  rule or drops a rule is surfaced as a sorted, decision-level diff.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from audio_harness import contracts as hc
from audio_harness import replay
from audio_harness.aliasing import (
    HarnessPin,
    MissingSnapshotError,
    PinVerificationError,
    resolve_alias,
    verify_pinned_snapshot,
)
from audio_harness.persistence import InMemoryHarnessRegistry, SnapshotIntegrityError

ROOT = Path(__file__).resolve().parent.parent
CASES_FIXTURE = ROOT / "eval" / "harness" / "cases" / "audio-source-inspection-seed.json"
BASELINE_REPORT = (
    ROOT / "eval" / "harness" / "baselines" / ("audio-source-inspection-seed.replay.json")
)

T0 = "2026-09-12T08:00:00+00:00"
PKG = "audio.source-inspection"

TRUE_PEAK = "measurements.true_peak_dbtp"
SAMPLE_RATE = "measurements.sample_rate_hz"
CODEC = "media.codec"
LOUDNESS = "measurements.loudness_lufs"


# ------------------------------------------------------------------ builders


def a_rule(
    rule_id: str,
    condition: object,
    *,
    policy: hc.MissingInputPolicy,
    severity: hc.RuleSeverity,
    name: str = "",
) -> hc.Rule:
    return hc.Rule(
        rule_id=rule_id,
        name=name or rule_id.split(".")[-1].replace("-", " ").title(),
        condition=condition,  # type: ignore[arg-type]
        missing_input_policy=policy,
        severity=severity,
        created_at=T0,
    )


def a_resolved_primitive(rule_ids: tuple[str, ...]) -> hc.ResolvedPrimitive:
    return hc.ResolvedPrimitive(
        primitive_id="audio.source-inspection.standard.delivery-qc",
        kind=hc.PrimitiveKind.STANDARD,
        name="Delivery QC",
        authority=hc.Authority.HARD,
        risk_level=hc.RiskLevel.LOW,
        goal="Delivery quality gate over measured audio.",
        rule_ids=rule_ids,
    )


def a_snapshot(
    snapshot_id: str,
    version: str,
    rules: tuple[hc.Rule, ...],
    *,
    compiled_at: str = T0,
) -> hc.HarnessSnapshot:
    return hc.HarnessSnapshot(
        snapshot_id=snapshot_id,
        package_id=PKG,
        version_id=f"{PKG}@{version}",
        compiler_version="audio-harness/0.1.0",
        compiled_at=compiled_at,
        primitives=(a_resolved_primitive(tuple(r.rule_id for r in rules)),),
        rules=rules,
        required_tools=(),
    )


def baseline_rules() -> tuple[hc.Rule, ...]:
    return (
        a_rule(
            "audio.source-inspection.rule.true-peak-ceiling",
            {"all": [{"var": TRUE_PEAK}, {"<=": [{"var": TRUE_PEAK}, -1.0]}]},
            policy=hc.MissingInputPolicy.FAIL,
            severity=hc.RuleSeverity.BLOCKING,
            name="True peak ceiling",
        ),
        a_rule(
            "audio.source-inspection.rule.sample-rate-floor",
            {">=": [{"var": SAMPLE_RATE}, 44100]},
            policy=hc.MissingInputPolicy.NOT_APPLICABLE,
            severity=hc.RuleSeverity.WARNING,
            name="Sample rate floor",
        ),
        a_rule(
            "audio.source-inspection.rule.codec-allowlist",
            {"in": [{"var": CODEC}, ["wav", "flac"]]},
            policy=hc.MissingInputPolicy.FAIL,
            severity=hc.RuleSeverity.BLOCKING,
            name="Codec allowlist",
        ),
    )


def candidate_rules() -> tuple[hc.Rule, ...]:
    """Stricter true-peak ceiling, same sample-rate floor, codec allowlist
    dropped, loudness-range floor added (the seeded regression shape)."""
    return (
        a_rule(
            "audio.source-inspection.rule.true-peak-ceiling",
            {"all": [{"var": TRUE_PEAK}, {"<=": [{"var": TRUE_PEAK}, -2.0]}]},
            policy=hc.MissingInputPolicy.FAIL,
            severity=hc.RuleSeverity.BLOCKING,
            name="True peak ceiling",
        ),
        a_rule(
            "audio.source-inspection.rule.sample-rate-floor",
            {">=": [{"var": SAMPLE_RATE}, 44100]},
            policy=hc.MissingInputPolicy.NOT_APPLICABLE,
            severity=hc.RuleSeverity.WARNING,
            name="Sample rate floor",
        ),
        a_rule(
            "audio.source-inspection.rule.loudness-range-floor",
            {">=": [{"var": LOUDNESS}, -18.0]},
            policy=hc.MissingInputPolicy.FAIL,
            severity=hc.RuleSeverity.WARNING,
            name="Loudness range floor",
        ),
    )


def seed_registry() -> InMemoryHarnessRegistry:
    registry = InMemoryHarnessRegistry()
    with registry.unit_of_work() as uow:
        uow.packages.add(
            hc.HarnessPackage(
                package_id=PKG,
                display_name="Source Inspection",
                description="Recording source quality inspection.",
                depends_on=(),
                created_at=T0,
                updated_at=T0,
            )
        )
        uow.versions.add(
            hc.HarnessVersion(
                package_id=PKG,
                version="1.0.0",
                status=hc.LifecycleStatus.ACTIVE,
                execution_mode=hc.ExecutionMode.RULE_AUTOMATED,
                risk_level=hc.RiskLevel.LOW,
                primitive_ids=("audio.source-inspection.standard.delivery-qc",),
                created_at=T0,
                created_by="seed",
            )
        )
        uow.versions.add(
            hc.HarnessVersion(
                package_id=PKG,
                version="1.1.0",
                status=hc.LifecycleStatus.REVIEWED,
                execution_mode=hc.ExecutionMode.RULE_AUTOMATED,
                risk_level=hc.RiskLevel.LOW,
                primitive_ids=("audio.source-inspection.standard.delivery-qc",),
                created_at=T0,
                created_by="seed",
            )
        )
        uow.snapshots.add(a_snapshot("hsnap.replay.seed.baseline", "1.0.0", baseline_rules()))
        uow.snapshots.add(a_snapshot("hsnap.replay.seed.candidate", "1.1.0", candidate_rules()))
        uow.aliases.set(
            hc.HarnessAlias(
                package_id=PKG,
                alias=hc.AliasKind.ACTIVE,
                version_id=f"{PKG}@1.0.0",
                updated_at=T0,
                updated_by="seed",
            ),
            expected_revision=0,
        )
        uow.aliases.set(
            hc.HarnessAlias(
                package_id=PKG,
                alias=hc.AliasKind.CANDIDATE,
                version_id=f"{PKG}@1.1.0",
                updated_at=T0,
                updated_by="seed",
            ),
            expected_revision=0,
        )
        uow.commit()
    return registry


def seed_pins(registry: InMemoryHarnessRegistry) -> tuple[HarnessPin, HarnessPin]:
    with registry.unit_of_work() as uow:
        baseline = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.ACTIVE, at=T0)
        candidate = resolve_alias(uow, package_id=PKG, alias=hc.AliasKind.CANDIDATE, at=T0)
    return baseline, candidate


def seed_cases() -> tuple[replay.ReplayCase, ...]:
    return (
        replay.ReplayCase(
            case_id="case.studio-reference.hot-master",
            description="Clipping master, wav 48k, healthy loudness.",
            inputs={
                "measurements": {
                    "true_peak_dbtp": 0.0,
                    "sample_rate_hz": 48000,
                    "loudness_lufs": -9.5,
                },
                "media": {"codec": "wav"},
            },
        ),
        replay.ReplayCase(
            case_id="case.studio-reference.borderline-peak",
            description="Peaks at -1.5 dBTP: inside the old ceiling, outside the new one.",
            inputs={
                "measurements": {"true_peak_dbtp": -1.5, "sample_rate_hz": 48000},
                "media": {"codec": "wav"},
            },
        ),
        replay.ReplayCase(
            case_id="case.field-recording.legacy-44k",
            description="Legacy mp3 field recording; loudness below the new floor.",
            inputs={
                "measurements": {
                    "true_peak_dbtp": -6.0,
                    "sample_rate_hz": 44100,
                    "loudness_lufs": -25.0,
                },
                "media": {"codec": "mp3"},
            },
        ),
    )


def a_spec(
    registry: InMemoryHarnessRegistry | None = None,
    *,
    replay_id: str = "replay.seed.audio-source-inspection",
) -> tuple[InMemoryHarnessRegistry, replay.ReplayRunSpec]:
    reg = registry if registry is not None else seed_registry()
    baseline, candidate = seed_pins(reg)
    spec = replay.ReplayRunSpec(
        replay_id=replay_id,
        package_id=PKG,
        baseline=baseline,
        candidate=candidate,
        cases=seed_cases(),
    )
    return reg, spec


# ------------------------------------------------------------ reproducibility


def test_same_pins_and_cases_produce_byte_identical_reports() -> None:
    registry, spec = a_spec()
    with registry.unit_of_work() as uow:
        first = replay.run_replay(spec, uow)
    with registry.unit_of_work() as uow:
        second = replay.run_replay(spec, uow)
    assert first.diffs, "seeded candidate must produce diffs for this fixture"
    assert first.report_hash == second.report_hash
    assert replay.canonical_report_bytes(first) == replay.canonical_report_bytes(second)


def test_baseline_equal_candidate_replay_has_empty_diff() -> None:
    registry, spec = a_spec()
    identity_spec = replay.ReplayRunSpec(
        replay_id="replay.identity-check",
        package_id=spec.package_id,
        baseline=spec.baseline,
        candidate=spec.baseline,
        cases=spec.cases,
    )
    with registry.unit_of_work() as uow:
        report = replay.run_replay(identity_spec, uow)
    assert report.diffs == ()
    assert report.baseline_decisions == report.candidate_decisions


def test_report_roundtrips_through_its_payload() -> None:
    registry, spec = a_spec()
    with registry.unit_of_work() as uow:
        report = replay.run_replay(spec, uow)
    payload = replay.report_payload(report)
    assert hc.content_hash({k: v for k, v in payload.items() if k != "report_hash"}) == (
        report.report_hash
    )
    assert replay.report_from_payload(payload) == report


# ---------------------------------------------------- seeded regression diff


def test_seeded_regression_is_detected_at_decision_level() -> None:
    registry, spec = a_spec()
    with registry.unit_of_work() as uow:
        report = replay.run_replay(spec, uow)

    by_key = {(d.case_id, d.rule_id): d for d in report.diffs}
    # deterministic ordering: sorted by (case_id, rule_id)
    assert list(report.diffs) == sorted(report.diffs, key=lambda d: (d.case_id, d.rule_id))

    # borderline-peak flips pass -> fail under the stricter candidate ceiling
    flip = by_key[
        ("case.studio-reference.borderline-peak", "audio.source-inspection.rule.true-peak-ceiling")
    ]
    assert flip.kind is replay.ReplayDiffKind.OUTCOME_CHANGED
    assert flip.baseline_outcome == "pass"
    assert flip.candidate_outcome == "fail"

    # codec allowlist exists only in baseline; loudness floor only in candidate
    for case_id in (c.case_id for c in spec.cases):
        removed = by_key[(case_id, "audio.source-inspection.rule.codec-allowlist")]
        assert removed.kind is replay.ReplayDiffKind.RULE_REMOVED
        assert removed.baseline_outcome is not None
        assert removed.candidate_outcome is None
        added = by_key[(case_id, "audio.source-inspection.rule.loudness-range-floor")]
        assert added.kind is replay.ReplayDiffKind.RULE_ADDED
        assert added.baseline_outcome is None
        assert added.candidate_outcome is not None

    # unchanged rules never appear in the diff
    assert not any(
        d.rule_id == "audio.source-inspection.rule.sample-rate-floor" for d in report.diffs
    )

    # per-case decisions preserve snapshot rule order and evaluator summaries
    borderline = next(
        c for c in report.baseline_decisions if c.case_id == "case.studio-reference.borderline-peak"
    )
    assert [d.rule_id for d in borderline.decisions] == [r.rule_id for r in baseline_rules()]
    assert all(d.summary for d in borderline.decisions)


def test_missing_input_policy_outcomes_are_part_of_decisions() -> None:
    registry, spec = a_spec()
    missing_case = replay.ReplayCase(
        case_id="case.archive.no-measurements",
        inputs={},
    )
    full_spec = replay.ReplayRunSpec(
        replay_id="replay.missing-input",
        package_id=spec.package_id,
        baseline=spec.baseline,
        candidate=spec.baseline,
        cases=(missing_case,),
    )
    with registry.unit_of_work() as uow:
        report = replay.run_replay(full_spec, uow)
    decisions = {d.rule_id: d.outcome for d in report.baseline_decisions[0].decisions}
    assert decisions["audio.source-inspection.rule.true-peak-ceiling"] == "fail"  # policy fail
    assert decisions["audio.source-inspection.rule.sample-rate-floor"] == "not_applicable"
    assert decisions["audio.source-inspection.rule.codec-allowlist"] == "fail"


# ------------------------------------------------------------- version pin


def test_alias_movement_never_reaches_a_replay() -> None:
    registry, spec = a_spec()
    with registry.unit_of_work() as uow:
        before = replay.run_replay(spec, uow)

    # a new version 2.0.0 goes active; the candidate alias also moves
    with registry.unit_of_work() as uow:
        uow.versions.add(
            hc.HarnessVersion(
                package_id=PKG,
                version="2.0.0",
                status=hc.LifecycleStatus.ACTIVE,
                execution_mode=hc.ExecutionMode.RULE_AUTOMATED,
                risk_level=hc.RiskLevel.LOW,
                primitive_ids=("audio.source-inspection.standard.delivery-qc",),
                created_at=T0,
                created_by="seed",
            )
        )
        uow.snapshots.add(a_snapshot("hsnap.replay.seed.two-oh", "2.0.0", baseline_rules()))
        uow.aliases.set(
            hc.HarnessAlias(
                package_id=PKG,
                alias=hc.AliasKind.ACTIVE,
                version_id=f"{PKG}@2.0.0",
                updated_at=T0,
                updated_by="release",
            ),
            expected_revision=1,
        )
        uow.commit()

    with registry.unit_of_work() as uow:
        after = replay.run_replay(spec, uow)
    assert after.baseline.snapshot_id == "hsnap.replay.seed.baseline"
    assert after.candidate.snapshot_id == "hsnap.replay.seed.candidate"
    assert replay.canonical_report_bytes(after) == replay.canonical_report_bytes(before)


def test_newer_compilation_same_version_does_not_hijack_replay() -> None:
    registry, spec = a_spec()
    with registry.unit_of_work() as uow:
        before = replay.run_replay(spec, uow)
    # a recompilation lands for the SAME candidate version after the pin
    with registry.unit_of_work() as uow:
        uow.snapshots.add(
            a_snapshot(
                "hsnap.replay.seed.candidate-newer",
                "1.1.0",
                candidate_rules(),
                compiled_at="2026-09-12T09:00:00+00:00",
            )
        )
        uow.commit()
    with registry.unit_of_work() as uow:
        after = replay.run_replay(spec, uow)
    assert after.candidate.snapshot_id == "hsnap.replay.seed.candidate"
    assert replay.canonical_report_bytes(after) == replay.canonical_report_bytes(before)


def _repin(pin: HarnessPin, **overrides: Any) -> HarnessPin:
    fields = {
        "package_id": pin.package_id,
        "alias": pin.alias,
        "alias_revision": pin.alias_revision,
        "version_id": pin.version_id,
        "snapshot_id": pin.snapshot_id,
        "content_hash": pin.content_hash,
        "execution_mode": pin.execution_mode,
        "risk_level": pin.risk_level,
        "resolved_at": pin.resolved_at,
    }
    fields.update(overrides)
    return HarnessPin(**fields)


def test_missing_or_mismatched_pin_fails_closed() -> None:
    registry, spec = a_spec()
    missing = _repin(spec.candidate, snapshot_id="hsnap.replay.gone")
    with registry.unit_of_work() as uow:
        with pytest.raises(MissingSnapshotError):
            replay.run_replay(
                replay.ReplayRunSpec(
                    replay_id="replay.missing",
                    package_id=PKG,
                    baseline=spec.baseline,
                    candidate=missing,
                    cases=spec.cases,
                ),
                uow,
            )

    wrong_hash = _repin(spec.candidate, content_hash="0" * 64)
    with registry.unit_of_work() as uow:
        with pytest.raises(PinVerificationError):
            replay.run_replay(
                replay.ReplayRunSpec(
                    replay_id="replay.wrong-hash",
                    package_id=PKG,
                    baseline=spec.baseline,
                    candidate=wrong_hash,
                    cases=spec.cases,
                ),
                uow,
            )

    wrong_version = _repin(spec.candidate, version_id=f"{PKG}@9.9.9")
    with registry.unit_of_work() as uow:
        with pytest.raises(PinVerificationError):
            replay.run_replay(
                replay.ReplayRunSpec(
                    replay_id="replay.wrong-version",
                    package_id=PKG,
                    baseline=spec.baseline,
                    candidate=wrong_version,
                    cases=spec.cases,
                ),
                uow,
            )


def test_tampered_registry_snapshot_fails_closed() -> None:
    registry, spec = a_spec()
    stored = registry.get_snapshot(spec.baseline.snapshot_id)
    assert stored is not None
    tampered_rules = (candidate_rules()[0],)  # different content, same claimed identity
    tampered = a_snapshot(stored.snapshot_id, "1.0.0", tampered_rules)
    object.__setattr__(tampered, "content_hash", stored.content_hash)
    registry._snapshots[stored.snapshot_id] = tampered  # white-box corruption

    with registry.unit_of_work() as uow:
        with pytest.raises(SnapshotIntegrityError):
            replay.run_replay(spec, uow)


# ----------------------------------------------------- dry run / non-mutation


def _deny(*args: Any, **kwargs: Any) -> None:
    raise AssertionError("replay must not mutate the registry")


class _NoWriteUnitOfWork:
    """Fail-closed facade: replay may only read snapshots."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def __enter__(self) -> _NoWriteUnitOfWork:
        self._inner.__enter__()
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self._inner.__exit__(exc_type, exc_value, traceback)

    @property
    def snapshots(self) -> Any:
        reader = self._inner.snapshots

        class _ReadOnly:
            get = reader.get
            add = staticmethod(_deny)
            get_for_version = reader.get_for_version

        return _ReadOnly()

    packages = property(_deny)
    versions = property(_deny)
    aliases = property(_deny)
    commit = staticmethod(_deny)
    rollback = staticmethod(_deny)


def test_replay_never_mutates_the_registry() -> None:
    registry, spec = a_spec()
    watched = ("_packages", "_versions", "_aliases", "_snapshots", "_snapshots_by_hash")
    before = {attr: copy.deepcopy(getattr(registry, attr)) for attr in watched}
    facade = _NoWriteUnitOfWork(registry.unit_of_work())
    with facade:
        replay.run_replay(spec, facade)
    after = {attr: copy.deepcopy(getattr(registry, attr)) for attr in watched}
    assert before == after


def test_replay_delegates_to_the_frozen_evaluator(monkeypatch: pytest.MonkeyPatch) -> None:
    registry, spec = a_spec()
    calls: list[str] = []
    original = replay.evaluate_rule

    def counting(rule: hc.Rule, inputs: Any) -> Any:
        calls.append(rule.rule_id)
        return original(rule, inputs)

    monkeypatch.setattr(replay, "evaluate_rule", counting)
    with registry.unit_of_work() as uow:
        report = replay.run_replay(spec, uow)
    expected = len(spec.cases) * (len(baseline_rules()) + len(candidate_rules()))
    assert len(calls) == expected
    assert report.baseline_decisions[0].decisions[0].rule_id in calls


# ------------------------------------------------------------- spec checks


def test_spec_rejects_cross_package_pins_duplicate_and_empty_cases() -> None:
    registry, spec = a_spec()
    other = _repin(
        spec.candidate, package_id="audio.other-package", version_id="audio.other-package@1.1.0"
    )
    with pytest.raises(hc.ContractValidationError):
        replay.ReplayRunSpec(
            replay_id="replay.cross-package",
            package_id=PKG,
            baseline=spec.baseline,
            candidate=other,
            cases=spec.cases,
        )
    with pytest.raises(hc.ContractValidationError):
        replay.ReplayRunSpec(
            replay_id="replay.empty",
            package_id=PKG,
            baseline=spec.baseline,
            candidate=spec.candidate,
            cases=(),
        )
    dup = spec.cases + spec.cases[:1]
    with pytest.raises(hc.ContractValidationError):
        replay.ReplayRunSpec(
            replay_id="replay.dup",
            package_id=PKG,
            baseline=spec.baseline,
            candidate=spec.candidate,
            cases=dup,
        )
    with pytest.raises((hc.ContractValidationError, hc.CanonicalizationError)):
        replay.ReplayCase(case_id="case.bad-set", inputs={"measurements": {1: "not a string key"}})


# --------------------------------------------------------------- fixtures


def test_case_fixture_loader_validates_the_canonical_format() -> None:
    payload = json.loads(CASES_FIXTURE.read_text(encoding="utf-8"))
    cases = replay.load_case_set(payload)
    assert cases == seed_cases()
    assert replay.case_set_hash(cases) == replay.case_set_hash(seed_cases())

    with pytest.raises(hc.ContractValidationError):
        replay.load_case_set({**payload, "schema": "apx.harness.not-it/v9"})
    with pytest.raises(hc.ContractValidationError):
        replay.load_case_set({**payload, "cases": []})
    with pytest.raises(hc.ContractValidationError):
        replay.load_case_set({**payload, "cases": payload["cases"] + [payload["cases"][0]]})
    with pytest.raises(hc.ContractValidationError):
        replay.load_case_set({**payload, "package_id": "Not-An-Identifier"})
    with pytest.raises(hc.ContractValidationError):
        replay.load_case_set({**payload, "unexpected": "field"})


def test_seed_fixture_replay_matches_the_checked_in_baseline_report() -> None:
    registry, spec = a_spec()
    with registry.unit_of_work() as uow:
        report = replay.run_replay(spec, uow)
    assert replay.canonical_report_bytes(report) == BASELINE_REPORT.read_bytes()
    # the fixture case set is exactly what the baseline report pinned
    assert report.case_set_hash == replay.case_set_hash(
        replay.load_case_set(json.loads(CASES_FIXTURE.read_text(encoding="utf-8")))
    )
    # verification of the pins used by the report still succeeds
    with registry.unit_of_work() as uow:
        assert verify_pinned_snapshot(uow, spec.baseline).snapshot_id == report.baseline.snapshot_id
