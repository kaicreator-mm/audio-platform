"""P0-13: the ``audio.delivery-qc`` seed harness.

The seed certifies a delivered asset against a CONFIGURABLE delivery profile
and must behave like any hand-authored package: frozen contract records in,
compiled snapshot out, registered through the P0-03 ports and pinnable
through P0-05 -- with no seed-specific execution path. These tests freeze:

* the rule result matrix over normal / edge / counterexample contexts and
  across MULTIPLE technical profiles (same input, different profile ->
  different outcome);
* the hard task boundary: no profile parameter is ever baked into a rule
  constant (the only rule numbers are the two published, profile-independent
  standard values);
* fail-closed profile semantics: a missing/unknown profile FAILs every
  profile rule, while a missing MEASUREMENT stays an explicit UNKNOWN that
  never raises a FAIL alert and never passes;
* the kind/authority interlock and provenance honesty (hard constraints cite
  published standards; engineering-default profiles are downgraded data);
* the measurement-key contract: every measurement var path is a key the v1.4
  analysis surface already emits, plus the two seed-defined context sections;
* compile -> register -> pin -> resolve end-to-end and snapshot hash
  determinism.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from audio_harness import compiler as hcomp
from audio_harness import contracts as hc
from audio_harness import rules_eval
from audio_harness.aliasing import HarnessPin, resolve_alias, verify_pinned_snapshot
from audio_harness.persistence import InMemoryHarnessRegistry
from audio_harness.seeds import delivery_qc as dq
from audio_harness.validation import validate_formspec

UTC = "2026-09-12T09:00:00+00:00"
OUTCOME = rules_eval.RuleEvaluationOutcome

#: Evaluation-context keys with their producers. Measurement/media keys are
#: emitted by the v1.4 analysis surface (no invented measurements); the
#: metadata and delivery_profile sections are seed-defined context data.
CONTEXT_KEYS: dict[str, str] = {
    "measurements.true_peak_dbtp": "audio_kernel.LoudnessMeter.true_peak_dbtp",
    "measurements.loudness_lufs": "audio_kernel.LoudnessMeter.integrated_lufs",
    "measurements.sample_rate_hz": "burmese_music.application.library.probe_media",
    "measurements.channels": "burmese_music.application.library.probe_media",
    "media.codec": "burmese_music.application.library.probe_media",
    "media.metadata_status": "burmese_music.application.library.probe_media",
    "metadata.missing_required_fields": "seed.missing_required_metadata(profile, observed)",
    "delivery_profile.profile_id": "seed.DeliveryProfile.context_parameters()",
    "delivery_profile.true_peak_ceiling_dbtp": "seed.DeliveryProfile.context_parameters()",
    "delivery_profile.sample_rates_hz": "seed.DeliveryProfile.context_parameters()",
    "delivery_profile.codecs": "seed.DeliveryProfile.context_parameters()",
    "delivery_profile.channel_counts": "seed.DeliveryProfile.context_parameters()",
    "delivery_profile.loudness_min_lufs": "seed.DeliveryProfile.context_parameters()",
    "delivery_profile.loudness_max_lufs": "seed.DeliveryProfile.context_parameters()",
}

RULE_SUFFIX = {rule_id: rule_id.rsplit(".", 1)[-1] for rule_id in dq.DELIVERY_QC_RULE_IDS}

#: A healthy streaming-compliant master (the "normal" fixture).
MASTER_MEASUREMENTS: dict[str, Any] = {
    "true_peak_dbtp": -2.0,
    "loudness_lufs": -14.0,
    "sample_rate_hz": 48000,
    "channels": 2,
}
MASTER_MEDIA: dict[str, Any] = {"codec": "wav", "metadata_status": "observed"}

STREAMING = "streaming-delivery"
R128 = "r128-broadcast"
ARCHIVE = "archive-lossless"


def context(
    profile_id: str | None,
    *,
    measurements: dict[str, Any] | None = None,
    media: dict[str, Any] | None = None,
    missing_metadata: list[str] | None = None,
) -> dict[str, Any]:
    """Assemble an evaluation context; ``profile_id=None`` leaves the
    delivery_profile section unmaterialized (missing/unknown profile)."""
    ctx: dict[str, Any] = {
        "measurements": {**MASTER_MEASUREMENTS, **(measurements or {})},
        "media": {**MASTER_MEDIA, **(media or {})},
        "metadata": {"missing_required_fields": missing_metadata or []},
    }
    if profile_id is not None:
        ctx["delivery_profile"] = dict(dq.DELIVERY_PROFILES[profile_id].context_parameters())
    return ctx


def evaluate(rule_id: str, inputs: dict[str, Any]) -> rules_eval.RuleEvaluationResult:
    """Evaluate one seed rule (by full id or short suffix) against ``inputs``."""
    seed = dq.build_delivery_qc_seed()
    full_id = rule_id if rule_id in seed.rule_index() else f"{dq.SEED_PACKAGE_ID}.rule.{rule_id}"
    return rules_eval.evaluate_rule(seed.rule_index()[full_id], inputs)


# ------------------------------------------------------------ identity


def test_seed_assembles_frozen_contract_records() -> None:
    seed = dq.build_delivery_qc_seed()

    assert seed.package.package_id == dq.SEED_PACKAGE_ID == "audio.delivery-qc"
    assert seed.package.depends_on == ()
    assert seed.version.version_id == "audio.delivery-qc@1.0.0"
    assert seed.version.status is hc.LifecycleStatus.ACTIVE
    assert seed.version.execution_mode is hc.DEFAULT_EXECUTION_MODE
    assert seed.version.execution_mode is not hc.ExecutionMode.AUTO_WITH_GATES

    # the released version releases exactly the authored primitives
    assert seed.version.primitive_ids == tuple(sorted(p.primitive_id for p in seed.primitives))
    assert all(p.status is hc.LifecycleStatus.ACTIVE for p in seed.primitives)

    assert tuple(r.rule_id for r in seed.rules) == dq.DELIVERY_QC_RULE_IDS
    assert RULE_SUFFIX == {
        "audio.delivery-qc.rule.loudness-silence-gate": "loudness-silence-gate",
        "audio.delivery-qc.rule.metadata-probe-observed": "metadata-probe-observed",
        "audio.delivery-qc.rule.profile-channel-layout": "profile-channel-layout",
        "audio.delivery-qc.rule.profile-codec-format": "profile-codec-format",
        "audio.delivery-qc.rule.profile-loudness-target": "profile-loudness-target",
        "audio.delivery-qc.rule.profile-required-metadata": "profile-required-metadata",
        "audio.delivery-qc.rule.profile-sample-rate": "profile-sample-rate",
        "audio.delivery-qc.rule.profile-true-peak-ceiling": "profile-true-peak-ceiling",
        "audio.delivery-qc.rule.true-peak-digital-full-scale": "true-peak-digital-full-scale",
    }
    # the profile-rule subset is exactly the rules reading delivery_profile.*
    profile_reading = {
        r.rule_id
        for r in seed.rules
        if any(path.startswith("delivery_profile.") for path in _var_paths(r.condition))
    }
    assert profile_reading == set(dq.PROFILE_RULE_IDS)
    for rule_id in dq.PROFILE_RULE_IDS:
        assert seed.rule_index()[rule_id].severity is hc.RuleSeverity.BLOCKING


# -------------------------------------------------------- profile catalog


def test_profile_catalog_is_multi_profile_and_honestly_graded() -> None:
    assert dq.DELIVERY_PROFILE_IDS == tuple(sorted(dq.DELIVERY_PROFILES))
    assert len(dq.DELIVERY_PROFILES) >= 2  # multi-profile matrix is the point
    assert set(dq.DELIVERY_PROFILES) == {STREAMING, R128, ARCHIVE}

    r128 = dq.DELIVERY_PROFILES[R128]
    # published EBU R 128 v5.0 values: -23 LUFS +/- 0.5 LU, -1 dBTP maximum
    assert (r128.loudness_min_lufs, r128.loudness_max_lufs) == (-23.5, -22.5)
    assert r128.true_peak_ceiling_dbtp == -1.0
    assert r128.provenance_refs[0].ref == "standard:ebu-r128-v5.0"
    assert "PUBLISHED" in r128.notes
    assert "ENGINEERING DEFAULTS" in r128.notes  # the non-R128 fields say so

    for profile_id in (STREAMING, ARCHIVE):
        profile = dq.DELIVERY_PROFILES[profile_id]
        assert "ENGINEERING DEFAULT" in profile.notes
        # the defaults are grounded in production evidence; a standard ref is
        # legitimate only for the fields whose values are published (both
        # profiles reuse the EBU R 128 -1 dBTP permitted maximum as ceiling)
        assert any(
            ref.kind is hc.SourceKind.PRODUCTION_EVIDENCE for ref in profile.provenance_refs
        ), f"{profile_id}: engineering-default profile needs production evidence"

    archive = dq.DELIVERY_PROFILES[ARCHIVE]
    assert archive.loudness_min_lufs is None and archive.loudness_max_lufs is None

    streaming = dq.DELIVERY_PROFILES[STREAMING]
    assert (streaming.loudness_min_lufs, streaming.loudness_max_lufs) == (-15.0, -13.0)


def test_profile_context_parameters_shape() -> None:
    streaming = dq.DELIVERY_PROFILES[STREAMING]
    section = streaming.context_parameters()
    assert section["profile_id"] == STREAMING
    assert section["true_peak_ceiling_dbtp"] == -1.0
    assert section["sample_rates_hz"] == [44100, 48000]
    assert section["codecs"] == ["flac", "wav"]
    assert section["channel_counts"] == [1, 2]
    assert section["loudness_min_lufs"] == -15.0
    assert section["loudness_max_lufs"] == -13.0

    archive_section = dq.DELIVERY_PROFILES[ARCHIVE].context_parameters()
    # a profile without a loudness window omits the bounds entirely: the
    # loudness-target rule treats their absence as declared non-applicability
    assert "loudness_min_lufs" not in archive_section
    assert "loudness_max_lufs" not in archive_section
    # required metadata feeds metadata.missing_required_fields, not the section
    assert all("required_metadata" not in key for key in archive_section)


@pytest.mark.parametrize(
    ("kwargs", "expected_fragment"),
    [
        ({"true_peak_ceiling_dbtp": 0.5}, "true peak ceiling"),
        ({"codecs": ()}, "codecs"),
        ({"loudness_min_lufs": None}, "both set or both None"),
        ({"loudness_min_lufs": -10.0, "loudness_max_lufs": -20.0}, "loudness_min_lufs"),
    ],
)
def test_invalid_profile_authoring_is_rejected(
    kwargs: dict[str, Any], expected_fragment: str
) -> None:
    template = dq.DELIVERY_PROFILES[STREAMING]
    with pytest.raises(ValueError, match=expected_fragment):
        dataclasses.replace(template, profile_id="broken-profile", **kwargs)


def test_missing_required_metadata_helper_is_deterministic() -> None:
    profile = dq.DELIVERY_PROFILES[R128]  # requires ("title", "version_id")
    assert dq.missing_required_metadata(profile, {"title": "Song", "version_id": "v1"}) == []
    assert dq.missing_required_metadata(profile, {"title": "Song"}) == ["version_id"]
    assert dq.missing_required_metadata(profile, {}) == ["title", "version_id"]
    # extra observed keys are irrelevant; output is sorted and deduplicated
    assert dq.missing_required_metadata(profile, {"extra": 1}) == ["title", "version_id"]


# --------------------------------------------------- rule result matrix


@pytest.mark.parametrize(
    ("context_kind", "inputs", "rule_id", "expected"),
    [
        # ---- normal: a healthy streaming master passes every check
        ("normal", context(STREAMING), "loudness-silence-gate", OUTCOME.PASS),
        ("normal", context(STREAMING), "metadata-probe-observed", OUTCOME.PASS),
        ("normal", context(STREAMING), "profile-channel-layout", OUTCOME.PASS),
        ("normal", context(STREAMING), "profile-codec-format", OUTCOME.PASS),
        ("normal", context(STREAMING), "profile-loudness-target", OUTCOME.PASS),
        ("normal", context(STREAMING), "profile-required-metadata", OUTCOME.PASS),
        ("normal", context(STREAMING), "profile-sample-rate", OUTCOME.PASS),
        ("normal", context(STREAMING), "profile-true-peak-ceiling", OUTCOME.PASS),
        ("normal", context(STREAMING), "true-peak-digital-full-scale", OUTCOME.PASS),
        # ---- same measurements under a different profile: different verdicts
        ("profile", context(R128), "profile-loudness-target", OUTCOME.FAIL),  # -14 vs [-23.5,-22.5]
        ("profile", context(ARCHIVE), "profile-loudness-target", OUTCOME.PASS),  # no window
        (
            "profile",
            context(R128, measurements={"loudness_lufs": -23.0}),
            "profile-loudness-target",
            OUTCOME.PASS,
        ),
        (
            "profile",
            context(STREAMING, measurements={"loudness_lufs": -23.0}),
            "profile-loudness-target",
            OUTCOME.FAIL,  # -23 vs streaming [-15, -13]
        ),
        (
            "profile",
            context(R128, measurements={"sample_rate_hz": 44100}),
            "profile-sample-rate",
            OUTCOME.FAIL,
        ),
        (
            "profile",
            context(STREAMING, measurements={"sample_rate_hz": 44100}),
            "profile-sample-rate",
            OUTCOME.PASS,
        ),
        (
            "profile",
            context(ARCHIVE, measurements={"sample_rate_hz": 96000}),
            "profile-sample-rate",
            OUTCOME.PASS,
        ),
        (
            "profile",
            context(STREAMING, measurements={"sample_rate_hz": 96000}),
            "profile-sample-rate",
            OUTCOME.FAIL,
        ),
        # ---- edge: exactly at each boundary is compliant
        (
            "edge",
            context(STREAMING, measurements={"true_peak_dbtp": -1.0}),
            "profile-true-peak-ceiling",
            OUTCOME.PASS,
        ),
        (
            "edge",
            context(STREAMING, measurements={"true_peak_dbtp": 0.0}),
            "profile-true-peak-ceiling",
            OUTCOME.FAIL,  # full scale still exceeds the profile's -1 dBTP ceiling
        ),
        (
            "edge",
            context(STREAMING, measurements={"true_peak_dbtp": 0.0}),
            "true-peak-digital-full-scale",
            OUTCOME.PASS,
        ),
        (
            "edge",
            context(STREAMING, measurements={"loudness_lufs": -15.0}),
            "profile-loudness-target",
            OUTCOME.PASS,
        ),
        (
            "edge",
            context(STREAMING, measurements={"loudness_lufs": -13.0}),
            "profile-loudness-target",
            OUTCOME.PASS,
        ),
        (
            "edge",
            context(R128, measurements={"loudness_lufs": -23.5}),
            "profile-loudness-target",
            OUTCOME.PASS,
        ),
        (
            "edge",
            context(R128, measurements={"loudness_lufs": -22.5}),
            "profile-loudness-target",
            OUTCOME.PASS,
        ),
        (
            "edge",
            context(STREAMING, measurements={"loudness_lufs": -70.0}),
            "loudness-silence-gate",
            OUTCOME.PASS,
        ),
        (
            "edge",
            context(STREAMING, measurements={"channels": 1}),
            "profile-channel-layout",
            OUTCOME.PASS,
        ),
        # ---- counterexamples: violations are detected deterministically
        (
            "counter",
            context(STREAMING, measurements={"true_peak_dbtp": -0.999}),
            "profile-true-peak-ceiling",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, measurements={"true_peak_dbtp": 0.3}),
            "profile-true-peak-ceiling",
            OUTCOME.FAIL,  # inter-sample over above the profile ceiling
        ),
        (
            "counter",
            context(STREAMING, measurements={"true_peak_dbtp": 0.3}),
            "true-peak-digital-full-scale",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, measurements={"loudness_lufs": -15.1}),
            "profile-loudness-target",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, measurements={"loudness_lufs": -12.9}),
            "profile-loudness-target",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(R128, measurements={"loudness_lufs": -23.6}),
            "profile-loudness-target",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(R128, measurements={"loudness_lufs": -22.4}),
            "profile-loudness-target",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, measurements={"loudness_lufs": -70.5}),
            "loudness-silence-gate",
            OUTCOME.FAIL,  # below the BS.1770 absolute gate: silence
        ),
        (
            "counter",
            context(STREAMING, measurements={"sample_rate_hz": 32000}),
            "profile-sample-rate",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, measurements={"channels": 6}),
            "profile-channel-layout",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, media={"codec": "mp3"}),
            "profile-codec-format",
            OUTCOME.FAIL,
        ),
        ("counter", context(ARCHIVE, media={"codec": "mp3"}), "profile-codec-format", OUTCOME.FAIL),
        (
            "counter",
            context(STREAMING, media={"metadata_status": "unavailable"}),
            "metadata-probe-observed",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, missing_metadata=["title"]),
            "profile-required-metadata",
            OUTCOME.FAIL,
        ),
        # type strictness: a string measurement never silently passes.
        # Cross-kind ordering is an evaluation error; cross-kind membership
        # ("in") is strict-equality false, i.e. a deterministic FAIL.
        (
            "counter",
            context(STREAMING, measurements={"sample_rate_hz": "48000"}),
            "profile-sample-rate",
            OUTCOME.FAIL,
        ),
        (
            "counter",
            context(STREAMING, measurements={"true_peak_dbtp": "-1.5"}),
            "profile-true-peak-ceiling",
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
    assert result.outcome is expected, f"{context_kind}/{rule_id}: trace={trace}"
    assert result.passed is (expected is OUTCOME.PASS)


def test_same_input_different_profiles_renders_different_verdicts() -> None:
    """The acceptance matrix in one place: one master file, three profiles."""
    seed = dq.build_delivery_qc_seed()
    inputs = context(None, measurements={"loudness_lufs": -14.0, "sample_rate_hz": 44100})
    verdicts: dict[str, dict[str, str]] = {}
    for profile_id in (STREAMING, R128, ARCHIVE):
        ctx = dict(inputs)
        ctx["delivery_profile"] = dict(dq.DELIVERY_PROFILES[profile_id].context_parameters())
        verdicts[profile_id] = {
            rule.rule_id: rules_eval.evaluate_rule(rule, ctx).outcome.value for rule in seed.rules
        }
    # the 44.1 kHz streaming-style master is compliant for streaming...
    assert verdicts[STREAMING]["audio.delivery-qc.rule.profile-sample-rate"] == "pass"
    assert verdicts[STREAMING]["audio.delivery-qc.rule.profile-loudness-target"] == "pass"
    # ...rejected by the broadcast profile on BOTH rate and loudness...
    assert verdicts[R128]["audio.delivery-qc.rule.profile-sample-rate"] == "fail"
    assert verdicts[R128]["audio.delivery-qc.rule.profile-loudness-target"] == "fail"
    # ...and rate-acceptable for archive with no loudness window to violate.
    assert verdicts[ARCHIVE]["audio.delivery-qc.rule.profile-sample-rate"] == "pass"
    assert verdicts[ARCHIVE]["audio.delivery-qc.rule.profile-loudness-target"] == "pass"


# --------------------------------------------- fail-closed profile semantics


@pytest.mark.parametrize("rule_id", dq.PROFILE_RULE_IDS)
def test_missing_or_unknown_profile_fails_closed(rule_id: str) -> None:
    """No materialized delivery_profile section: every profile rule FAILs
    (reject), never a PASS and never a silent skip -- with or without the
    measurements being present."""
    for inputs in (context(None), context(None, measurements={"loudness_lufs": -200.0})):
        result = evaluate(rule_id, inputs)
        assert result.outcome is OUTCOME.FAIL
        assert result.passed is False


def test_missing_profile_does_not_disturb_global_rules() -> None:
    """The profile-independent rules evaluate normally without a profile."""
    inputs = context(None)
    assert evaluate("loudness-silence-gate", inputs).outcome is OUTCOME.PASS
    assert evaluate("true-peak-digital-full-scale", inputs).outcome is OUTCOME.PASS
    assert evaluate("metadata-probe-observed", inputs).outcome is OUTCOME.PASS


@pytest.mark.parametrize(
    ("drop_param", "rule_id", "expected"),
    [
        # a missing single profile parameter is a context-construction bug:
        # escalation (UNKNOWN), never a pass
        ("codecs", "profile-codec-format", OUTCOME.UNKNOWN),
        ("true_peak_ceiling_dbtp", "profile-true-peak-ceiling", OUTCOME.UNKNOWN),
        ("channel_counts", "profile-channel-layout", OUTCOME.UNKNOWN),
        ("sample_rates_hz", "profile-sample-rate", OUTCOME.UNKNOWN),
        # a HALF-materialized loudness window fails closed outright: exactly
        # one bound present is neither a window nor a declared non-applicability
        ("loudness_max_lufs", "profile-loudness-target", OUTCOME.FAIL),
        ("loudness_min_lufs", "profile-loudness-target", OUTCOME.FAIL),
    ],
)
def test_partial_profile_materialization_never_passes(
    drop_param: str, rule_id: str, expected: rules_eval.RuleEvaluationOutcome
) -> None:
    inputs = context(STREAMING)
    del inputs["delivery_profile"][drop_param]
    result = evaluate(rule_id, inputs)
    assert result.outcome is expected
    assert result.passed is False


@pytest.mark.parametrize(
    ("drop", "affected"),
    [
        ("true_peak_dbtp", ("profile-true-peak-ceiling", "true-peak-digital-full-scale")),
        ("loudness_lufs", ("profile-loudness-target", "loudness-silence-gate")),
        ("sample_rate_hz", ("profile-sample-rate",)),
        ("channels", ("profile-channel-layout",)),
        ("codec", ("profile-codec-format",)),
    ],
)
def test_missing_measurements_fail_closed_as_explicit_unknown(
    drop: str, affected: tuple[str, ...]
) -> None:
    """Missing measurement with a VALID profile: explicit UNKNOWN for exactly
    the reading rules; every other rule still evaluates; nothing new alerts."""
    inputs = context(STREAMING)
    if drop in inputs["measurements"]:
        del inputs["measurements"][drop]
    else:
        del inputs["media"][drop]
    seed = dq.build_delivery_qc_seed()
    for rule in seed.rules:
        result = rules_eval.evaluate_rule(rule, inputs)
        if rule.rule_id.rsplit(".", 1)[-1] in affected:
            assert result.outcome is OUTCOME.UNKNOWN, f"{rule.rule_id}: {result.summary}"
            assert result.missing_policy is hc.MissingInputPolicy.UNKNOWN
            assert result.missing_policy_applied is True
            assert result.summary.startswith("missing input(s)")
        else:
            assert result.outcome is not OUTCOME.FAIL, (
                f"{rule.rule_id}: missing {drop} raised a false alert ({result.summary})"
            )


def test_missing_metadata_key_is_unknown_not_alert() -> None:
    inputs = context(STREAMING)
    del inputs["metadata"]
    result = evaluate("profile-required-metadata", inputs)
    assert result.outcome is OUTCOME.UNKNOWN
    assert result.outcome is not OUTCOME.FAIL


def test_missing_metadata_status_is_unknown_not_alert() -> None:
    inputs = context(STREAMING)
    del inputs["media"]["metadata_status"]
    result = evaluate("metadata-probe-observed", inputs)
    assert result.outcome is OUTCOME.UNKNOWN
    assert result.outcome is not OUTCOME.FAIL


def test_archive_profile_without_loudness_window_passes_without_measurement() -> None:
    """A no-window profile is data-declared non-applicable for the loudness
    target; the global silence gate still guards silence (UNKNOWN here)."""
    inputs = context(ARCHIVE)
    del inputs["measurements"]["loudness_lufs"]
    assert evaluate("profile-loudness-target", inputs).outcome is OUTCOME.PASS
    assert evaluate("loudness-silence-gate", inputs).outcome is OUTCOME.UNKNOWN


def test_empty_context_fail_closed_everywhere() -> None:
    """Completely empty context: measurement rules are UNKNOWN (escalate);
    profile rules FAIL (unprofiled deliveries are rejected, not skipped)."""
    seed = dq.build_delivery_qc_seed()
    for rule in seed.rules:
        result = rules_eval.evaluate_rule(rule, {})
        assert result.passed is False
        if rule.rule_id in dq.PROFILE_RULE_IDS:
            assert result.outcome is OUTCOME.FAIL
        else:
            assert result.outcome is OUTCOME.UNKNOWN


def test_every_check_rule_defaults_to_unknown_policy() -> None:
    seed = dq.build_delivery_qc_seed()
    for rule in seed.rules:
        assert rule.missing_input_policy is hc.MissingInputPolicy.UNKNOWN


def test_context_shape_errors_are_fail_closed_errors() -> None:
    """A context whose shape contradicts the declared structure is an ERROR
    (fail-closed), never a PASS. Without a materialized profile the same
    malformed context fails closed as a profile FAIL (false dominates)."""
    shape_error = context(STREAMING)
    shape_error["measurements"] = ["not", "a", "mapping"]
    result = evaluate("profile-true-peak-ceiling", shape_error)
    assert result.outcome is OUTCOME.ERROR
    assert result.passed is False

    no_profile = {"measurements": ["not", "a", "mapping"]}
    result = evaluate("profile-true-peak-ceiling", no_profile)
    assert result.outcome is OUTCOME.FAIL
    assert result.passed is False


# ------------------------------------- profile parameters never become rules


def _numeric_literals(node: Any) -> set[float]:
    if isinstance(node, dict):
        return {v for value in node.values() for v in _numeric_literals(value)}
    if isinstance(node, list):
        return {v for item in node for v in _numeric_literals(item)}
    if isinstance(node, bool) or node is None:
        return set()
    if isinstance(node, (int, float)):
        return {float(node)}
    return set()


def _string_literals(node: Any) -> set[str]:
    if isinstance(node, dict):
        return {v for value in node.values() for v in _string_literals(value)}
    if isinstance(node, list):
        return {v for item in node for v in _string_literals(item)}
    return {node} if isinstance(node, str) else set()


def test_no_profile_parameter_is_baked_into_any_rule() -> None:
    """The acceptance criterion, mechanically: the ONLY numbers inside rule
    conditions are the two published, profile-independent standard values
    (-70 LUFS BS.1770 absolute gate; 0.0 dBTP digital full scale). Every
    delivery-target number arrives as delivery_profile.* context data."""
    seed = dq.build_delivery_qc_seed()
    allowed = {
        "audio.delivery-qc.rule.loudness-silence-gate": {-70.0},
        "audio.delivery-qc.rule.true-peak-digital-full-scale": {0.0},
    }
    for rule in seed.rules:
        literals = _numeric_literals(rule.condition)
        assert literals == allowed.get(rule.rule_id, set()), (
            f"{rule.rule_id} bakes numeric constant(s) {sorted(literals)} into a rule; "
            "profile parameters must be evaluation-context data"
        )
        strings = _string_literals(rule.condition)
        assert not (strings & set(dq.DELIVERY_PROFILE_IDS)), (
            f"{rule.rule_id} references a profile id in its condition"
        )
    # the only remaining string literals are var paths and the probe status
    probe_strings = _string_literals(
        seed.rule_index()["audio.delivery-qc.rule.metadata-probe-observed"].condition
    )
    assert probe_strings == {"media.metadata_status", "observed"}


def test_profile_catalog_numbers_differ_across_profiles() -> None:
    """Same check face, different data: the loudness windows and rate lists of
    the three profiles are genuinely different parameter sets."""
    profiles = dq.DELIVERY_PROFILES
    windows = {
        (profiles[p].loudness_min_lufs, profiles[p].loudness_max_lufs) for p in (STREAMING, R128)
    }
    assert len(windows) == 2
    rates = {profiles[p].sample_rates_hz for p in (STREAMING, R128, ARCHIVE)}
    assert len(rates) == 3


# ------------------------------------------------ kind/authority interlock


def test_primitive_kinds_and_authorities_respect_the_interlock() -> None:
    seed = dq.build_delivery_qc_seed()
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
        (hc.PrimitiveKind.CONSTRAINT, hc.Authority.SUGGESTION, ("some.rule",)),
        (hc.PrimitiveKind.CONSTRAINT, hc.Authority.HARD, ()),
        (hc.PrimitiveKind.PREFERENCE, hc.Authority.PREFERENCE, ("some.rule",)),
        (hc.PrimitiveKind.CONVENTION, hc.Authority.CONTEXT, ("some.rule",)),
        (hc.PrimitiveKind.CREATIVE_EXCEPTION, hc.Authority.CREATIVE_EXCEPTION, ("some.rule",)),
        (hc.PrimitiveKind.FAILURE_MODE, hc.Authority.DESCRIPTIVE, ("some.rule",)),
        (hc.PrimitiveKind.VALIDATION, hc.Authority.PROCEDURAL, ("some.rule",)),
        (hc.PrimitiveKind.DECISION_MODEL, hc.Authority.PROCEDURAL, ("some.rule",)),
    ],
)
def test_illegal_kind_authority_combinations_are_unconstructible(
    kind: hc.PrimitiveKind, authority: hc.Authority, rule_ids: tuple[str, ...]
) -> None:
    template = dq.build_delivery_qc_seed().primitives[0]
    with pytest.raises(hc.ContractValidationError):
        dataclasses.replace(
            template,
            primitive_id="audio.delivery-qc.illegal",
            kind=kind,
            authority=authority,
            rule_ids=rule_ids,
        )


def test_provenance_honesty() -> None:
    """Hard constraints cite published standards only; techniques grounding
    engineering defaults always carry production evidence; soft knowledge
    (LRA, over-compression) never binds rules."""
    seed = dq.build_delivery_qc_seed()
    by_id = {p.primitive_id: p for p in seed.primitives}
    standard_refs = {
        ref.ref
        for p in seed.primitives
        for ref in p.provenance_refs
        if ref.kind is hc.SourceKind.STANDARD
    }
    assert standard_refs == {"standard:ebu-r128-v5.0", "standard:itu-r-bs1770-5"}

    constraints = [p for p in seed.primitives if p.kind is hc.PrimitiveKind.CONSTRAINT]
    assert len(constraints) == 2
    for constraint in constraints:
        assert constraint.authority is hc.Authority.HARD
        assert constraint.provenance_refs  # the two published facts
        assert all(ref.kind is hc.SourceKind.STANDARD for ref in constraint.provenance_refs)

    techniques = [p for p in seed.primitives if p.kind is hc.PrimitiveKind.TECHNIQUE]
    assert len(techniques) == 7
    for technique in techniques:
        assert technique.authority is hc.Authority.CONDITIONAL
        assert any(
            ref.kind is hc.SourceKind.PRODUCTION_EVIDENCE for ref in technique.provenance_refs
        ), f"{technique.primitive_id}: engineering-default technique needs production evidence"

    # knowledge without a calibrated bound (LRA, over-compression) never
    # binds rules
    lra = by_id["audio.delivery-qc.checklist.loudness-range-review"]
    compressed = by_id["audio.delivery-qc.failure-mode.over-compressed-master"]
    assert lra.rule_ids == () and compressed.rule_ids == ()
    assert lra.kind not in hc.RULE_BEARING_KINDS
    assert compressed.kind not in hc.RULE_BEARING_KINDS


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
    seed = dq.build_delivery_qc_seed()
    for rule in seed.rules:
        paths = _var_paths(rule.condition)
        assert paths, f"{rule.rule_id} must reference at least one measurement"
        unknown = paths - set(CONTEXT_KEYS)
        assert not unknown, (
            f"{rule.rule_id} invents measurement key(s) {sorted(unknown)}; "
            "rules may only read keys the v1.4 analysis surface emits or the "
            "seed-defined context sections"
        )


def test_rule_conditions_are_typed_ast_data() -> None:
    seed = dq.build_delivery_qc_seed()
    for rule in seed.rules:
        hc.validate_rule_condition(rule.condition, f"seed/{rule.rule_id}")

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
    first = dq.compile_delivery_qc_snapshot(snapshot_id="snap-dq-1", compiled_at=UTC)
    again = dq.compile_delivery_qc_snapshot(snapshot_id="snap-dq-1", compiled_at=UTC)
    assert first.verify_integrity() is True
    assert again.verify_integrity() is True
    assert first.content_hash == again.content_hash

    other_identity = dq.compile_delivery_qc_snapshot(snapshot_id="snap-dq-2", compiled_at=UTC)
    assert other_identity.content_hash != first.content_hash
    assert other_identity.verify_integrity() is True

    seed = dq.build_delivery_qc_seed()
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
    mutated_seed = dq.DeliveryQCSeed(
        package=seed.package,
        version=seed.version,
        primitives=mutated,
        rules=seed.rules,
        formspec=seed.formspec,
        profiles=seed.profiles,
        required_tools=seed.required_tools,
    )
    third = dq.compile_delivery_qc_snapshot(mutated_seed, snapshot_id="snap-dq-1", compiled_at=UTC)
    assert third.content_hash == first.content_hash  # authoring state never hashes


def test_compile_requires_the_tool_catalog() -> None:
    seed = dq.build_delivery_qc_seed()
    with pytest.raises(hcomp.CapabilityViolation):
        hcomp.compile_snapshot(
            {seed.package.package_id: seed.authoring()},
            seed.package.package_id,
            snapshot_id="snap-dq-uncataloged",
            compiled_at=UTC,
        )


def test_compile_register_pin_resolve_end_to_end() -> None:
    registry = InMemoryHarnessRegistry()
    snapshot = dq.register_delivery_qc(registry)

    assert snapshot.package_id == dq.SEED_PACKAGE_ID
    assert snapshot.version_id == "audio.delivery-qc@1.0.0"
    assert snapshot.verify_integrity() is True
    assert tuple(r.rule_id for r in snapshot.rules) == dq.DELIVERY_QC_RULE_IDS
    assert snapshot.required_tools == ("loudness_meter", "media_probe")
    assert len(snapshot.primitives) == len(dq.build_delivery_qc_seed().primitives)
    # provenance travels with the snapshot (union of released primitives)
    assert {ref.ref for ref in snapshot.provenance_refs} >= {
        "standard:ebu-r128-v5.0",
        "standard:itu-r-bs1770-5",
    }

    with registry.unit_of_work() as uow:
        pin = resolve_alias(uow, package_id=dq.SEED_PACKAGE_ID, alias=hc.AliasKind.ACTIVE, at=UTC)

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


def test_seed_packages_do_not_collide_in_one_registry() -> None:
    """Delivery QC and source inspection are independent packages; both
    register and resolve side by side in the same registry."""
    from audio_harness.seeds import source_inspection as si

    registry = InMemoryHarnessRegistry()
    dq.register_delivery_qc(registry)
    si.register_source_inspection(registry)

    with registry.unit_of_work() as uow:
        dq_pin = resolve_alias(
            uow, package_id=dq.SEED_PACKAGE_ID, alias=hc.AliasKind.ACTIVE, at=UTC
        )
        si_pin = resolve_alias(
            uow, package_id=si.SEED_PACKAGE_ID, alias=hc.AliasKind.ACTIVE, at=UTC
        )
    assert dq_pin.version_id != si_pin.version_id
    assert dq_pin.package_id == dq.SEED_PACKAGE_ID
    assert si_pin.package_id == si.SEED_PACKAGE_ID


# --------------------------------------------------------------- formspec


def test_formspec_uses_allowlisted_components_and_validates() -> None:
    seed = dq.build_delivery_qc_seed()
    spec = seed.formspec

    assert spec.formspec_id == "audio.delivery-qc.form.certify-delivery"
    allowed = set(hc.FormWidget)
    for field in spec.fields:
        assert field.widget in allowed
    # P0-07 deep validation (widget/schema coherence, guards) must accept it
    validate_formspec(spec)

    # the profile selector is generated from the catalog and is required
    selector = next(f for f in spec.fields if f.field_id == "delivery_profile_id")
    assert selector.widget is hc.FormWidget.SINGLE_SELECT
    assert selector.required is True
    assert [opt.value for opt in selector.options] == list(dq.DELIVERY_PROFILE_IDS)
    assert selector.value_schema["enum"] == list(dq.DELIVERY_PROFILE_IDS)
    # every option hint carries its provenance honesty label
    for option in selector.options:
        assert "PUBLISHED" in option.hint or "ENGINEERING DEFAULT" in option.hint

    display_widgets = {hc.FormWidget.EXPLANATION, hc.FormWidget.RISK_NOTICE}
    display = [f for f in spec.fields if f.widget in display_widgets]
    assert display and all(not f.required for f in display)

    # advisory notes never widen any rule: optional free text
    notes = next(f for f in spec.fields if f.field_id == "delivery_notes")
    assert notes.widget is hc.FormWidget.TEXT_SHORT
    assert notes.required is False
