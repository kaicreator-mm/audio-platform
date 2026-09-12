"""P0-12: the ``audio.source-inspection`` seed harness.

The seed is the first replayable professional harness and must behave like
any hand-authored package: frozen contract records in, compiled snapshot out,
registered through the P0-03 ports and pinnable through P0-05 -- with no
seed-specific execution path. These tests freeze:

* the rule result matrix over normal / edge / counterexample contexts;
* fail-closed missing-measurement semantics (explicit UNKNOWN, never PASS)
  and the false-positive guard (missing evidence never raises a FAIL alert);
* read-only alignment with the committed P0-14 replay assets;
* the kind/authority interlock (soft knowledge cannot bind rules) and
  provenance honesty (hard rules cite published standards; engineering
  defaults are downgraded);
* the measurement-key contract: every rule var path is a key the v1.4
  analysis surface already emits (no invented measurements);
* compile -> register -> pin -> resolve end-to-end and snapshot hash
  determinism.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import pytest
from audio_harness import compiler as hcomp
from audio_harness import contracts as hc
from audio_harness import rules_eval
from audio_harness.aliasing import HarnessPin, resolve_alias, verify_pinned_snapshot
from audio_harness.persistence import InMemoryHarnessRegistry
from audio_harness.seeds import source_inspection as si
from audio_harness.validation import validate_formspec

REPO_ROOT = Path(__file__).resolve().parents[1]
REPLAY_CASES = REPO_ROOT / "eval" / "harness" / "cases" / "audio-source-inspection-seed.json"
REPLAY_BASELINE = (
    REPO_ROOT / "eval" / "harness" / "baselines" / "audio-source-inspection-seed.replay.json"
)

UTC = "2026-09-12T08:00:00+00:00"

#: Evaluation-context keys the v1.4 analysis surface actually emits, with the
#: producing code. The seed may not reference anything outside this mapping
#: ("re-use existing Analysis, never invent measurements").
V14_MEASUREMENT_PRODUCERS: dict[str, str] = {
    "measurements.true_peak_dbtp": "audio_kernel.LoudnessMeter.true_peak_dbtp",
    "measurements.loudness_lufs": "audio_kernel.LoudnessMeter.integrated_lufs",
    "measurements.sample_rate_hz": "burmese_music.application.library.probe_media",
    "measurements.channels": "burmese_music.application.library.probe_media",
    "measurements.duration_seconds": "burmese_music.application.library.probe_media",
    "media.codec": "burmese_music.application.library.probe_media",
}

RULE_SUFFIX = {rule_id: rule_id.rsplit(".", 1)[-1] for rule_id in si.SOURCE_INSPECTION_RULE_IDS}

# Normal / edge / counterexample evaluation contexts. Every context carries
# only keys from V14_MEASUREMENT_PRODUCERS.
CTX_NORMAL: dict[str, Any] = {
    "measurements": {
        "true_peak_dbtp": -6.0,
        "loudness_lufs": -18.0,
        "sample_rate_hz": 48000,
        "channels": 2,
        "duration_seconds": 212.5,
    },
    "media": {"codec": "wav"},
}

OUTCOME = rules_eval.RuleEvaluationOutcome


def evaluate(rule_id: str, inputs: dict[str, Any]) -> rules_eval.RuleEvaluationResult:
    """Evaluate one seed rule (by full id or short suffix) against ``inputs``."""
    seed = si.build_source_inspection_seed()
    full_id = rule_id if rule_id in seed.rule_index() else f"{si.SEED_PACKAGE_ID}.rule.{rule_id}"
    return rules_eval.evaluate_rule(seed.rule_index()[full_id], inputs)


# ------------------------------------------------------------ identity


def test_seed_assembles_frozen_contract_records() -> None:
    seed = si.build_source_inspection_seed()

    assert seed.package.package_id == si.SEED_PACKAGE_ID == "audio.source-inspection"
    assert seed.package.depends_on == ()
    assert seed.version.version_id == "audio.source-inspection@1.0.0"
    assert seed.version.status is hc.LifecycleStatus.ACTIVE
    assert seed.version.execution_mode is hc.DEFAULT_EXECUTION_MODE
    assert seed.version.execution_mode is not hc.ExecutionMode.AUTO_WITH_GATES

    # the released version releases exactly the authored primitives
    assert seed.version.primitive_ids == tuple(sorted(p.primitive_id for p in seed.primitives))
    assert all(p.status is hc.LifecycleStatus.ACTIVE for p in seed.primitives)

    # rule ids follow the committed replay asset naming
    assert tuple(r.rule_id for r in seed.rules) == si.SOURCE_INSPECTION_RULE_IDS
    assert RULE_SUFFIX == {
        "audio.source-inspection.rule.codec-allowlist": "codec-allowlist",
        "audio.source-inspection.rule.loudness-silence-gate": "loudness-silence-gate",
        "audio.source-inspection.rule.sample-rate-floor": "sample-rate-floor",
        "audio.source-inspection.rule.true-peak-ceiling": "true-peak-ceiling",
    }


# --------------------------------------------------- rule result matrix


@pytest.mark.parametrize(
    ("context_kind", "inputs", "rule_id", "expected"),
    [
        # ---- normal: a healthy studio source passes every check
        ("normal", CTX_NORMAL, "true-peak-ceiling", OUTCOME.PASS),
        ("normal", CTX_NORMAL, "loudness-silence-gate", OUTCOME.PASS),
        ("normal", CTX_NORMAL, "sample-rate-floor", OUTCOME.PASS),
        ("normal", CTX_NORMAL, "codec-allowlist", OUTCOME.PASS),
        # ---- edge: exactly at each boundary is compliant
        ("edge", {"measurements": {"true_peak_dbtp": -1.0}}, "true-peak-ceiling", OUTCOME.PASS),
        ("edge", {"measurements": {"loudness_lufs": -70.0}}, "loudness-silence-gate", OUTCOME.PASS),
        ("edge", {"measurements": {"sample_rate_hz": 44100}}, "sample-rate-floor", OUTCOME.PASS),
        ("edge", {"media": {"codec": "flac"}}, "codec-allowlist", OUTCOME.PASS),
        # ---- counterexamples: violations are detected deterministically
        ("counter", {"measurements": {"true_peak_dbtp": 0.0}}, "true-peak-ceiling", OUTCOME.FAIL),
        (
            "counter",
            {"measurements": {"true_peak_dbtp": 0.3}},
            "true-peak-ceiling",
            OUTCOME.FAIL,  # inter-sample overs above digital full scale
        ),
        (
            "counter",
            {"measurements": {"true_peak_dbtp": -0.999}},
            "true-peak-ceiling",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            {"measurements": {"loudness_lufs": -70.5}},
            "loudness-silence-gate",
            OUTCOME.FAIL,  # below the BS.1770 absolute gate: silence
        ),
        (
            "counter",
            {"measurements": {"loudness_lufs": -80.0}},
            "loudness-silence-gate",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            {"measurements": {"sample_rate_hz": 32000}},
            "sample-rate-floor",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            {"measurements": {"sample_rate_hz": 22050}},
            "sample-rate-floor",
            OUTCOME.FAIL,
        ),
        ("counter", {"media": {"codec": "mp3"}}, "codec-allowlist", OUTCOME.FAIL),
        ("counter", {"media": {"codec": "aac"}}, "codec-allowlist", OUTCOME.FAIL),
        ("counter", {"media": {"codec": "opus"}}, "codec-allowlist", OUTCOME.FAIL),
        # type strictness: a string measurement never silently passes a
        # numeric comparison (cross-kind ordering is an evaluation error)
        (
            "counter",
            {"measurements": {"true_peak_dbtp": "-1.5"}},
            "true-peak-ceiling",
            OUTCOME.ERROR,
        ),
    ],
)
def test_rule_result_matrix(
    context_kind: str,
    inputs: dict[str, Any],
    rule_id: str,
    expected: rules_eval.RuleEvaluationOutcome,
) -> None:
    result = evaluate(rule_id, inputs)
    trace = [(e.node_path, e.detail) for e in result.trace]
    assert result.outcome is expected, f"{context_kind}/{RULE_SUFFIX[rule_id]}: trace={trace}"
    assert result.passed is (expected is OUTCOME.PASS)


# --------------------------------------------- missing evidence semantics


@pytest.mark.parametrize("rule_id", si.SOURCE_INSPECTION_RULE_IDS)
def test_missing_measurements_fail_closed_as_explicit_unknown(rule_id: str) -> None:
    """No measurement at all: never PASS, and no FAIL alert either."""
    result = evaluate(rule_id, {})
    assert result.outcome is OUTCOME.UNKNOWN
    assert result.passed is False
    assert result.missing_policy is hc.MissingInputPolicy.UNKNOWN
    assert result.missing_policy_applied is True
    assert result.summary.startswith("missing input(s)")


@pytest.mark.parametrize(
    ("inputs", "rule_id"),
    [
        # evidence for OTHER checks present does not manufacture evidence here
        ({"media": {"codec": "mp3"}}, "true-peak-ceiling"),
        ({"measurements": {"sample_rate_hz": 8000}}, "loudness-silence-gate"),
        ({"measurements": {"loudness_lufs": -5.0}}, "sample-rate-floor"),
        ({"measurements": {"true_peak_dbtp": 1.2}}, "codec-allowlist"),
        # empty sections are missing evidence, not healthy silence
        ({"measurements": {}, "media": {}}, "true-peak-ceiling"),
    ],
)
def test_no_alert_without_evidence(inputs: dict[str, Any], rule_id: str) -> None:
    """False-positive guard: missing evidence must not raise a FAIL alert."""
    result = evaluate(rule_id, inputs)
    assert result.outcome is OUTCOME.UNKNOWN
    assert result.outcome is not OUTCOME.FAIL


def test_every_check_rule_defaults_to_unknown_policy() -> None:
    seed = si.build_source_inspection_seed()
    for rule in seed.rules:
        assert rule.missing_input_policy is hc.MissingInputPolicy.UNKNOWN


def test_context_shape_errors_are_fail_closed_errors() -> None:
    """A context whose shape contradicts the declared structure is an ERROR
    (fail-closed), never a PASS and never a silent unknown-pass."""
    result = evaluate("true-peak-ceiling", {"measurements": ["not", "a", "mapping"]})
    assert result.outcome is OUTCOME.ERROR
    assert result.passed is False


# --------------------------------------- committed replay asset alignment


def test_committed_replay_cases_still_align_read_only() -> None:
    """The seed must reproduce the committed P0-14 baseline decisions for
    every rule those assets pin. The files are read-only inputs here."""
    cases = json.loads(REPLAY_CASES.read_text(encoding="utf-8"))
    baseline = json.loads(REPLAY_BASELINE.read_text(encoding="utf-8"))
    seed = si.build_source_inspection_seed()
    assert cases["package_id"] == baseline["package_id"] == si.SEED_PACKAGE_ID

    expected = {
        decision["rule_id"]: decision["outcome"]
        for entry in baseline["baseline_decisions"]
        if entry["case_id"] == "case.studio-reference.hot-master"
        for decision in entry["decisions"]
    }
    for rule_id in si.SOURCE_INSPECTION_RULE_IDS:
        assert rule_id in seed.rule_index()
        if rule_id in expected:
            assert expected[rule_id] in {"pass", "fail"}

    for case in cases["cases"]:
        outcomes = {
            rule.rule_id: rules_eval.evaluate_rule(rule, case["inputs"]).outcome.value
            for rule in seed.rules
        }
        pinned = {
            decision["rule_id"]: decision["outcome"]
            for entry in baseline["baseline_decisions"]
            if entry["case_id"] == case["case_id"]
            for decision in entry["decisions"]
        }
        # every pinned rule id exists in the seed and reproduces its outcome
        for rule_id, outcome in pinned.items():
            assert rule_id in outcomes, f"{case['case_id']}: {rule_id} vanished from the seed"
            assert outcomes[rule_id] == outcome, (
                f"{case['case_id']}/{rule_id}: seed says {outcomes[rule_id]}, "
                f"committed baseline says {outcome}"
            )
        # rules the baseline does not pin add no new FAIL alerts
        for rule_id, outcome in outcomes.items():
            if rule_id not in pinned:
                assert outcome != "fail", (
                    f"{case['case_id']}/{rule_id}: extra rule raises a new alert"
                )


# ------------------------------------------------ kind/authority interlock


def test_primitive_kinds_and_authorities_respect_the_interlock() -> None:
    seed = si.build_source_inspection_seed()
    for primitive in seed.primitives:
        assert primitive.authority in hc.KIND_ALLOWED_AUTHORITIES[primitive.kind]
        rule_bearing = primitive.kind in hc.RULE_BEARING_KINDS
        assert rule_bearing == bool(primitive.rule_ids), (
            f"{primitive.primitive_id}: rule binding must follow RULE_BEARING_KINDS"
        )
        if primitive.authority in hc.EXECUTABLE_AUTHORITIES:
            assert primitive.rule_ids
            assert primitive.provenance_refs, "executable authority requires provenance"
        else:
            assert not primitive.rule_ids


@pytest.mark.parametrize(
    ("kind", "authority", "rule_ids"),
    [
        # a constraint can never be suggestion-grade
        (hc.PrimitiveKind.CONSTRAINT, hc.Authority.SUGGESTION, ("some.rule",)),
        # a constraint must be hard, and hard requires a bound rule
        (hc.PrimitiveKind.CONSTRAINT, hc.Authority.HARD, ()),
        # soft kinds can never bind rules at all
        (hc.PrimitiveKind.PREFERENCE, hc.Authority.PREFERENCE, ("some.rule",)),
        (hc.PrimitiveKind.CONVENTION, hc.Authority.CONTEXT, ("some.rule",)),
        (hc.PrimitiveKind.CREATIVE_EXCEPTION, hc.Authority.CREATIVE_EXCEPTION, ("some.rule",)),
        (hc.PrimitiveKind.FAILURE_MODE, hc.Authority.DESCRIPTIVE, ("some.rule",)),
        (hc.PrimitiveKind.VALIDATION, hc.Authority.PROCEDURAL, ("some.rule",)),
    ],
)
def test_illegal_kind_authority_combinations_are_unconstructible(
    kind: hc.PrimitiveKind, authority: hc.Authority, rule_ids: tuple[str, ...]
) -> None:
    template = si.build_source_inspection_seed().primitives[0]
    with pytest.raises(hc.ContractValidationError):
        dataclasses.replace(
            template,
            primitive_id="audio.source-inspection.illegal",
            kind=kind,
            authority=authority,
            rule_ids=rule_ids,
        )


def test_provenance_honesty() -> None:
    """Standard refs appear only for the two published standard values;
    engineering-default checks are downgraded and carry production evidence."""
    seed = si.build_source_inspection_seed()
    by_id = {p.primitive_id: p for p in seed.primitives}
    standard_refs = {
        ref.ref
        for p in seed.primitives
        for ref in p.provenance_refs
        if ref.kind is hc.SourceKind.STANDARD
    }
    assert standard_refs == {"standard:ebu-r128-v5.0", "standard:itu-r-bs1770-5"}

    ceiling = by_id["audio.source-inspection.constraint.true-peak-ceiling"]
    silence = by_id["audio.source-inspection.constraint.loudness-silence-gate"]
    assert ceiling.authority is hc.Authority.HARD
    assert silence.authority is hc.Authority.HARD

    # engineering defaults: downgraded authority + WARNING severity + label
    for tech_id in (
        "audio.source-inspection.technique.sample-rate-floor",
        "audio.source-inspection.technique.codec-allowlist",
    ):
        primitive = by_id[tech_id]
        assert primitive.authority is hc.Authority.CONDITIONAL
        assert "ENGINEERING DEFAULT" in primitive.description
        assert all(
            ref.kind is hc.SourceKind.PRODUCTION_EVIDENCE for ref in primitive.provenance_refs
        )
    rules = seed.rule_index()
    for rule_id in (
        "audio.source-inspection.rule.sample-rate-floor",
        "audio.source-inspection.rule.codec-allowlist",
    ):
        assert rules[rule_id].severity is hc.RuleSeverity.WARNING

    # knowledge without a v1.4 measurement (noise, phase) never binds rules
    noise = by_id["audio.source-inspection.failure-mode.high-noise-floor"]
    phase = by_id["audio.source-inspection.checklist.phase-inspection"]
    assert noise.rule_ids == () and phase.rule_ids == ()
    assert noise.kind not in hc.RULE_BEARING_KINDS
    assert phase.kind not in hc.RULE_BEARING_KINDS


# ------------------------------------------------- measurement-key contract


def _var_paths(node: Any) -> set[str]:
    if isinstance(node, dict):
        if set(node) == {"var"}:
            return {node["var"]}
        return {p for value in node.values() for p in _var_paths(value)}
    if isinstance(node, list):
        return {p for item in node for p in _var_paths(item)}
    return set()


def test_rule_inputs_reuse_existing_v14_analysis_measurements() -> None:
    seed = si.build_source_inspection_seed()
    for rule in seed.rules:
        paths = _var_paths(rule.condition)
        assert paths, f"{rule.rule_id} must reference at least one measurement"
        unknown = paths - set(V14_MEASUREMENT_PRODUCERS)
        assert not unknown, (
            f"{rule.rule_id} invents measurement key(s) {sorted(unknown)}; "
            "rules may only read keys the v1.4 analysis surface emits"
        )


def test_rule_conditions_are_typed_ast_data() -> None:
    seed = si.build_source_inspection_seed()
    for rule in seed.rules:
        hc.validate_rule_condition(rule.condition, f"seed/{rule.rule_id}")

        # no invented operators beyond the frozen vocabulary (structural)
        def _operators(node: Any) -> set[str]:
            if isinstance(node, dict):
                keys = set(node)
                if keys & hc.RULE_OPERATORS:
                    return (keys & hc.RULE_OPERATORS) | {
                        op for value in node.values() for op in _operators(value)
                    }
                return {op for value in node.values() for op in _operators(value)}
            if isinstance(node, list):
                return {op for item in node for op in _operators(item)}
            return set()

        assert _operators(rule.condition) <= hc.RULE_OPERATORS


# ------------------------------------------- compile / register / pin / resolve


def test_compile_is_deterministic_and_authoring_state_free() -> None:
    first = si.compile_source_inspection_snapshot(snapshot_id="snap-1", compiled_at=UTC)
    again = si.compile_source_inspection_snapshot(snapshot_id="snap-1", compiled_at=UTC)
    assert first.verify_integrity() is True
    assert again.verify_integrity() is True
    # identical authoring content + identical identity -> identical hash
    assert first.content_hash == again.content_hash

    # identity fields are part of the payload: changing them changes the hash
    other_identity = si.compile_source_inspection_snapshot(snapshot_id="snap-2", compiled_at=UTC)
    assert other_identity.content_hash != first.content_hash
    assert other_identity.verify_integrity() is True

    seed = si.build_source_inspection_seed()
    mutated = tuple(
        dataclasses.replace(
            p,
            notes="authoring note",
            confidence=0.9,
            review=hc.ReviewMetadata(
                reviewer="reviewer", decision=hc.ReviewDecision.APPROVED, reviewed_at=UTC
            ),
        )
        for p in seed.primitives
    )
    mutated_seed = si.SourceInspectionSeed(
        package=seed.package,
        version=seed.version,
        primitives=mutated,
        rules=seed.rules,
        formspec=seed.formspec,
        required_tools=seed.required_tools,
    )
    third = si.compile_source_inspection_snapshot(
        mutated_seed, snapshot_id="snap-1", compiled_at=UTC
    )
    assert third.content_hash == first.content_hash  # authoring state never hashes


def test_compile_requires_the_tool_catalog() -> None:
    seed = si.build_source_inspection_seed()
    with pytest.raises(hcomp.CapabilityViolation):
        hcomp.compile_snapshot(
            {seed.package.package_id: seed.authoring()},
            seed.package.package_id,
            snapshot_id="snap-uncataloged",
            compiled_at=UTC,
        )


def test_compile_register_pin_resolve_end_to_end() -> None:
    registry = InMemoryHarnessRegistry()
    snapshot = si.register_source_inspection(registry)

    assert snapshot.package_id == si.SEED_PACKAGE_ID
    assert snapshot.version_id == "audio.source-inspection@1.0.0"
    assert snapshot.verify_integrity() is True
    assert tuple(r.rule_id for r in snapshot.rules) == si.SOURCE_INSPECTION_RULE_IDS
    assert snapshot.required_tools == ("loudness_meter", "media_probe")
    assert len(snapshot.primitives) == len(si.build_source_inspection_seed().primitives)
    # provenance travels with the snapshot (union of released primitives)
    assert {ref.ref for ref in snapshot.provenance_refs} >= {
        "standard:ebu-r128-v5.0",
        "standard:itu-r-bs1770-5",
    }

    with registry.unit_of_work() as uow:
        pin = resolve_alias(uow, package_id=si.SEED_PACKAGE_ID, alias=hc.AliasKind.ACTIVE, at=UTC)

    assert isinstance(pin, HarnessPin)
    assert pin.version_id == snapshot.version_id
    assert pin.snapshot_id == snapshot.snapshot_id
    assert pin.content_hash == snapshot.content_hash
    assert pin.alias_revision == 1
    assert pin.execution_mode is hc.ExecutionMode.ASSISTED
    assert pin.risk_level is hc.RiskLevel.MEDIUM

    # resolve-once: verification reloads the pinned snapshot by id only
    with registry.unit_of_work() as uow:
        reloaded = verify_pinned_snapshot(uow, pin)
    assert reloaded == snapshot


# --------------------------------------------------------------- formspec


def test_formspec_uses_allowlisted_components_and_validates() -> None:
    seed = si.build_source_inspection_seed()
    spec = seed.formspec

    assert spec.formspec_id == "audio.source-inspection.form.inspect-source"
    allowed = set(hc.FormWidget)
    for field in spec.fields:
        assert field.widget in allowed
    # P0-07 deep validation (widget/schema coherence, guards) must accept it
    validate_formspec(spec)

    single = next(f for f in spec.fields if f.widget is hc.FormWidget.SINGLE_SELECT)
    assert [opt.value for opt in single.options] == list(single.value_schema["enum"])

    display_widgets = {hc.FormWidget.EXPLANATION, hc.FormWidget.RISK_NOTICE}
    display = [f for f in spec.fields if f.widget in display_widgets]
    assert display and all(not f.required for f in display)

    # the advisory ceiling never widens the hard -1 dBTP rule: it is optional
    ceiling = next(f for f in spec.fields if f.field_id == "intended_true_peak_ceiling_dbtp")
    assert ceiling.widget is hc.FormWidget.NUMBER
    assert ceiling.required is False
    assert ceiling.value_schema["maximum"] == 0.0
