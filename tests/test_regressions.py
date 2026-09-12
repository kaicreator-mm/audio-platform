"""Regression tests for every counterexample an external review constructed.

All of them passed the suite that existed at the time. Those suites encoded the
DESIGN DECISIONS ("is the field named right, is it in the right place") but not
the IMPLEMENTATION INVARIANTS ("can code actually violate this rule"). Closing
that gap is what this file is for.
"""

from __future__ import annotations

import dataclasses
import subprocess
import sys
from pathlib import Path

import pytest
from adapters.generation.base import (
    GeneratedAsset,
    GenerationCandidate,
    GenerationCapabilities,
    GenerationResult,
)
from adapters.tts.base import (
    SyntheticVoiceBinding,
    SyntheticVoiceRequest,
    SyntheticVoiceResult,
    VoiceMode,
)
from burmese_music.diagnosis import DiagnosticPolicy, UnitMismatch, compare
from burmese_music.domain import DecisionRequired, PerformanceSource, SourceRecommendation
from burmese_music.fingerprint import Fingerprint, FingerprintProvenance
from burmese_music.qc.thresholds import Calibration
from burmese_music.services import SyntheticVoiceRefused, UseKey, synthesise
from burmese_music.services import policy as voice_policy
from eval_harness import (
    DatasetManifest,
    EvalGate,
    EvalRun,
    EvalSpec,
    ManifestEntry,
    MetricDirection,
    MetricSource,
    MetricSpec,
    ObjectiveMeasure,
    Rating,
    load_protocol,
    specs,
)
from media_core import (
    ArtifactBlob,
    ArtifactStore,
    Asset,
    Evidence,
    EvidenceRequirement,
    FrozenMapping,
    LineageGraph,
    Measurement,
    MissingEvidence,
    SampleRange,
    TransformOperation,
    Validity,
    freeze,
)
from media_core.canonical_data import NotCanonicalData, content_hash

ROOT = Path(__file__).resolve().parent.parent
_TEST_PROTOCOL = load_protocol("tests/fixtures/eval-protocol-v1.json", root=ROOT)


def _fixture_evidence(
    spec_id: str,
    candidate: str,
    run_id: str,
    *,
    passed: bool,
    run_ref: str,
    spec_hash: str | None = None,
) -> Evidence:
    spec_hash = spec_hash or content_hash({"schema": "test-spec/v1", "spec_id": spec_id})
    dataset_hash = content_hash({"schema": "test-dataset/v1", "spec_id": spec_id})
    run_payload = {
        "schema": "test-run/v1",
        "spec_id": spec_id,
        "spec_hash": spec_hash,
        "run_id": run_id,
        "candidate": candidate,
        "dataset_hash": dataset_hash,
    }
    results = {
        "schema": "test-result/v1",
        "spec_id": spec_id,
        "spec_hash": spec_hash,
        "candidate": candidate,
        "passed": passed,
        "metric_results": [],
    }
    return Evidence.build(
        spec_id=spec_id,
        spec_hash=spec_hash,
        run_id=run_id,
        candidate=candidate,
        dataset_hash=dataset_hash,
        results=results,
        passed=passed,
        run_ref=run_ref,
        run_payload=run_payload,
    )


def _passed_evidence(
    spec_id: str = "calibration-v1", candidate: str = "candidate", run_id: str = "run-1"
) -> Evidence:
    return _fixture_evidence(
        spec_id,
        candidate,
        run_id,
        passed=True,
        run_ref=f"fixtures/{run_id}.jsonl",
    )


def _requirement(evidence: Evidence) -> EvidenceRequirement:
    return EvidenceRequirement(evidence.spec_id, evidence.spec_hash, evidence.candidate)


def _voice_evidence(key: UseKey, passed: bool = True) -> Evidence:
    return _fixture_evidence(
        key.expected_eval_spec_id,
        key.eval_candidate,
        "voice-run",
        passed=passed,
        run_ref="fixtures/voice-run.jsonl",
        spec_hash=key.expected_eval_spec_hash,
    )


# 1 -- the sharpest one: a "frozen" record corrupting its own cache index -------


def test_frozen_dataclass_contents_are_actually_frozen() -> None:
    op = TransformOperation(
        id="op1",
        type="media.transform.generic",
        inputs=(),
        output_version_id="v1",
        parameters={"gain": 2, "nested": {"a": [1, 2]}},
    )
    with pytest.raises(TypeError):
        op.parameters["gain"] = 99
    with pytest.raises(TypeError):
        op.parameters["nested"]["a"] = 3


def test_frozen_mapping_to_dict_thaws_nested_sequences() -> None:
    frozen = freeze({"items": [{"nested": [{"value": 1}]}]})

    assert frozen.to_dict() == {"items": [{"nested": [{"value": 1}]}]}
    assert type(frozen.to_dict()["items"][0]) is dict
    assert type(frozen.to_dict()["items"][0]["nested"][0]) is dict


def test_direct_frozen_mapping_uses_canonical_data_validation() -> None:
    with pytest.raises(NotCanonicalData):
        FrozenMapping({1: "not-a-string-key"})  # type: ignore[dict-item]


def test_artifact_cannot_drift_away_from_its_own_cache_key() -> None:
    """Previously: store an artifact, mutate parameters, and the cache key
    changed while the store still indexed the old one -- an immutable record
    breaking the index that pointed at it, in the very type that carries
    provenance."""
    blob = ArtifactBlob(
        id="a1",
        type="media.artifact.fingerprint",
        producer="x",
        model_checkpoint="c",
        preprocessing_version="canonical_v1",
        input_audio_hash="h",
        schema_version="1.0",
        payload_uri="s3://x",
        payload_hash="p",
        parameters={"device": "cuda"},
    )
    store = ArtifactStore()
    store.put(blob, version_id="v1")
    key = blob.cache_key
    with pytest.raises(TypeError):
        blob.parameters["device"] = "cpu"
    assert blob.cache_key == key
    assert store.get_by_key(key) is blob


def test_identical_computation_is_reused_across_versions() -> None:
    """Same input, producer and checkpoint => one blob, linked twice. The old
    model fused the product with its owner, so cross-version reuse -- exactly
    when reuse matters most -- was impossible."""
    common = dict(
        type="media.artifact.fingerprint",
        producer="x",
        model_checkpoint="c",
        preprocessing_version="canonical_v1",
        input_audio_hash="same-hash",
        schema_version="1.0",
        payload_uri="s3://x",
        payload_hash="p",
    )
    store = ArtifactStore()
    a = store.put(ArtifactBlob(id="a1", **common), version_id="v1")
    b = store.put(ArtifactBlob(id="a2", **common), version_id="v2")
    assert a is b
    assert store.has("v1", common["type"]) and store.has("v2", common["type"])


# 2 -- a 0.01 confidence used to count as diagnostic ---------------------------


def test_core_no_longer_decides_what_is_diagnostic() -> None:
    m = Measurement(1.0, Validity.VALID)
    assert not hasattr(m, "is_diagnostic_grade")


def test_confidence_must_be_a_probability() -> None:
    with pytest.raises(ValueError):
        Measurement(
            1.0,
            Validity.DERIVED,
            derived_from=("x",),
            calibrated_confidence=1.5,
            calibration_model="m",
        )


def test_tiny_confidence_does_not_pass_the_policy() -> None:
    evidence = _passed_evidence()
    policy = DiagnosticPolicy(
        version="t",
        source_evidence=evidence,
        source_requirement=_requirement(evidence),
        min_confidence={"mix.vocal_to_inst_db": 0.72},
        allowed_metrics=("mix.vocal_to_inst_db",),
    )
    weak = Measurement(
        2.1,
        Validity.DERIVED,
        "dB",
        derived_from=("separation",),
        calibrated_confidence=0.01,
        calibration_model="m",
    )
    strong = Measurement(
        2.1,
        Validity.DERIVED,
        "dB",
        derived_from=("separation",),
        calibrated_confidence=0.80,
        calibration_model="m",
    )
    assert not policy.permits(weak, "mix.vocal_to_inst_db")
    assert policy.permits(strong, "mix.vocal_to_inst_db")


def test_phase_one_policy_admits_only_deterministic_measurements() -> None:
    policy = DiagnosticPolicy.phase_one()
    assert policy.permits(Measurement(-11.2, Validity.VALID, "LUFS"), "mix.lufs")
    assert not policy.permits(
        Measurement(
            2.1,
            Validity.DERIVED,
            "dB",
            derived_from=("separation",),
            calibrated_confidence=0.99,
            calibration_model="m",
        ),
        "mix.vocal_to_inst_db",
    )


# 3 -- an unreliable reference used to yield a definitive gap -------------------


def _fp(**layers) -> Fingerprint:
    return Fingerprint(
        provenance=FingerprintProvenance(
            input_audio_hash="h",
            preprocessing_version="canonical_v1",
            metric_extractors={"mix.lufs": "loudness@1", "mix.x": "e@1"},
            metric_weight_hashes={},
            extractor_config_hash="c",
            computed_at="t",
        ),
        **layers,
    )


def test_unreliable_reference_poisons_the_gap() -> None:
    target = _fp(mix={"lufs": Measurement(-15.4, Validity.VALID, "LUFS")})
    reference = _fp(mix={"lufs": Measurement(-11.2, Validity.UNRELIABLE, "LUFS")})
    gap = compare(target, reference)[0]
    assert gap.value == pytest.approx(-4.2)
    # Previously: gap inherited only the target's validity and was phrased as
    # "you are exactly 4.2 dB below" on the strength of a meaningless reference.
    assert not gap.may_be_phrased_definitively(DiagnosticPolicy.phase_one())
    assert gap.delta.validity is Validity.UNRELIABLE


def test_two_valid_sides_give_a_definitive_gap() -> None:
    target = _fp(mix={"lufs": Measurement(-15.4, Validity.VALID, "LUFS")})
    reference = _fp(mix={"lufs": Measurement(-11.2, Validity.VALID, "LUFS")})
    gap = compare(target, reference)[0]
    assert gap.may_be_phrased_definitively(DiagnosticPolicy.phase_one())


def test_one_gate_not_two() -> None:
    """Measurement and Gap previously disagreed: a calibrated DERIVED value was
    'diagnostic grade' to one and never definitive to the other."""
    evidence = _passed_evidence()
    policy = DiagnosticPolicy(
        version="t",
        source_evidence=evidence,
        source_requirement=_requirement(evidence),
        min_confidence={"mix.x": 0.5},
        allowed_metrics=("mix.x",),
    )
    m = Measurement(
        1.0, Validity.DERIVED, derived_from=("s",), calibrated_confidence=0.9, calibration_model="m"
    )
    target, reference = _fp(mix={"x": m}), _fp(mix={"x": m})
    assert policy.permits(m, "mix.x")
    assert compare(target, reference)[0].may_be_phrased_definitively(policy)


# 4 -- 19 of 20 items unrated used to PASS the project's stop condition ---------


def _manifest(n: int) -> DatasetManifest:
    return DatasetManifest(
        name="diagnosis",
        version="v1",
        entries=tuple(ManifestEntry(f"i{i}", f"hash{i}", f"s3://{i}") for i in range(n)),
    )


def test_sparse_ratings_cannot_pass_the_stop_condition() -> None:
    run = EvalRun(
        spec=specs.DIAGNOSIS_USEFULNESS, candidate="mix+structure", manifest=_manifest(20)
    )
    run = dataclasses.replace(
        run,
        ratings=tuple(Rating("i0", f"r{k}", "actionability", 5.0) for k in range(3)),
    )
    result = run.evaluate()
    assert not result.passed
    assert any("coverage" in f for f in result.failures)
    coverage = run.evaluate_metric(specs.DIAGNOSIS_USEFULNESS.metrics[0]).item_coverage
    assert coverage == pytest.approx(0.05)


def test_full_coverage_with_three_raters_each_passes() -> None:
    run = EvalRun(
        spec=dataclasses.replace(specs.DIAGNOSIS_USEFULNESS, protocol=_TEST_PROTOCOL),
        candidate="mix+structure",
        manifest=_manifest(10),
    )
    run = dataclasses.replace(
        run,
        ratings=tuple(
            Rating(f"i{i}", f"r{k}", "actionability", 4.0) for i in range(10) for k in range(3)
        ),
    )
    assert run.evaluate().passed


def test_thin_items_are_named() -> None:
    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=_manifest(10))
    ratings = [Rating(f"i{i}", f"r{k}", "actionability", 4.0) for i in range(10) for k in range(3)]
    run = dataclasses.replace(
        run,
        ratings=tuple(
            rating for rating in ratings if not (rating.item_id == "i7" and rating.rater_id == "r2")
        ),
    )
    result = run.evaluate()
    assert not result.passed
    assert any("i7" in f for f in result.failures)


def test_objective_benchmark_is_not_ranked_by_opinion() -> None:
    """An alignment benchmark ranked by mean opinion score was a category
    error -- it would be won by whichever pipeline reviewers merely liked."""
    spec = specs.ALIGNMENT
    assert spec.gate.ranking_metric == "boundary_mae_ms"
    m = spec.metric("boundary_mae_ms")
    assert m.direction.value == "lower_is_better"
    assert m.source.value == "objective"


# 5 -- an unapproved recommendation used to look effective ---------------------


def test_undecided_recommendation_has_no_source() -> None:
    rec = SourceRecommendation(
        span=SampleRange.from_seconds(0, 4),
        proposed_source=PerformanceSource.CLONE,
        reasons=("backing role", "low mix exposure"),
    )
    assert rec.decided_source is None
    with pytest.raises(DecisionRequired):
        rec.require_decision()


def test_human_decision_overrides_the_proposal() -> None:
    rec = SourceRecommendation(SampleRange.from_seconds(0, 4), PerformanceSource.CLONE, ())
    decided = dataclasses.replace(rec, decided_by_human=PerformanceSource.HUMAN)
    assert decided.require_decision() is PerformanceSource.HUMAN


def test_no_attribute_makes_the_bypass_easy() -> None:
    """`synthesise(rec.effective_source)` must not be expressible."""
    rec = SourceRecommendation(SampleRange.from_seconds(0, 4), PerformanceSource.CLONE, ())
    assert not hasattr(rec, "effective_source")


# -- synthetic voice: gate, identity and rights -------------------------------


def _binding(provider: str = "prov-a", mode: VoiceMode = VoiceMode.GENERIC_TTS):
    return SyntheticVoiceBinding(provider, "m1", "c1", mode)


def _use_key(
    provider: str = "prov-a",
    mode: VoiceMode = VoiceMode.GENERIC_TTS,
    use_case: str = "guide_vocal",
    *,
    spec_hash: str | None = None,
) -> UseKey:
    return UseKey(
        "my",
        _binding(provider, mode),
        use_case,
        spec_hash or specs.SYNTHETIC_INTELLIGIBILITY.spec_hash,
    )


def test_an_approval_does_not_transfer_across_provider_mode_or_use_case() -> None:
    granted = _use_key()
    voice_policy.approve(granted, _voice_evidence(granted))
    voice_policy.approval_for(granted)

    lead = _use_key(use_case="lead")
    assert lead.eval_candidate != granted.eval_candidate
    with pytest.raises(SyntheticVoiceRefused):
        voice_policy.approve(lead, _voice_evidence(granted))

    for other in (
        _use_key("prov-b"),
        _use_key(mode=VoiceMode.CLONE),
        _use_key(use_case="lead"),
        _use_key(spec_hash=content_hash({"different": "spec"})),
    ):
        with pytest.raises(SyntheticVoiceRefused):
            voice_policy.approval_for(other)


def test_an_approval_must_come_from_a_passed_run() -> None:
    """`GatePass(score=4.9)` used to be constructible by anyone, so the
    'phase-0 gate' was a name in the code rather than a gate."""
    key = _use_key("prov-x")
    with pytest.raises(MissingEvidence):
        voice_policy.approve(key, _voice_evidence(key, passed=False))


def test_synthetic_candidate_identity_has_no_delimiter_collisions() -> None:
    left = UseKey(
        "my",
        SyntheticVoiceBinding("provider/model", "name", "checkpoint", VoiceMode.GENERIC_TTS),
        "guide",
        specs.SYNTHETIC_INTELLIGIBILITY.spec_hash,
    )
    right = UseKey(
        "my",
        SyntheticVoiceBinding("provider", "model/name", "checkpoint", VoiceMode.GENERIC_TTS),
        "guide",
        specs.SYNTHETIC_INTELLIGIBILITY.spec_hash,
    )

    assert left.eval_candidate != right.eval_candidate


def test_approval_for_one_provider_cannot_run_another() -> None:
    """Previously the call site checked the key and then invoked whatever
    provider object it was handed."""
    key = _use_key("prov-a", use_case="backing")
    voice_policy.approve(key, _voice_evidence(key))

    class Impostor:
        binding = _binding("prov-b")

        def synthesise(self, request):  # pragma: no cover - must not be reached
            raise AssertionError("must not run")

    with pytest.raises(SyntheticVoiceRefused):
        synthesise(Impostor(), key, SyntheticVoiceRequest("t", "v", "my", "project"))


def test_cloning_requires_a_clone_licence() -> None:
    key = _use_key(mode=VoiceMode.CLONE, use_case="backing")
    voice_policy.approve(key, _voice_evidence(key))

    class Provider:
        binding = key.binding

        def synthesise(self, request):  # pragma: no cover - must not be reached
            raise AssertionError("must not run")

    with pytest.raises(SyntheticVoiceRefused):
        synthesise(
            Provider(),
            key,
            SyntheticVoiceRequest("t", "v", "my", "project"),
            licences=[],
        )


# -- capability honesty --------------------------------------------------------


def test_section_regeneration_is_not_local_refinement() -> None:
    """It is still a generation call, so it is not free. Only stems allow
    'make the vocal louder' as a mix parameter."""
    caps = GenerationCapabilities(provider_id="p", section_regeneration=True)
    assert not caps.supports_local_refinement
    assert GenerationCapabilities(provider_id="p", stems=True).supports_local_refinement


# -- the workspace actually installs ------------------------------------------


def test_workspace_is_installable() -> None:
    """`pip install -e .` used to fail outright: flat layout, multiple top-level
    packages. Imports worked only by path convention, so the module boundary was
    a naming habit rather than a real one."""
    for mod in (
        "media_core",
        "audio_kernel",
        "adapters",
        "burmese_music",
        "eval_harness",
        "audio_platform_cli",
    ):
        __import__(mod)


def test_cli_entry_point_runs() -> None:
    out = subprocess.run(
        [sys.executable, "-m", "audio_platform_cli.main", "status"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert out.returncode == 0
    assert "canonical sample rate" in out.stdout


# =============================================================================
# Round 3 counterexamples
# =============================================================================


def test_freeze_rejects_what_the_hasher_cannot_encode() -> None:
    """freeze() advertised "JSON-ish" and accepted Decimal, set and NaN; the
    cache key then called json.dumps and blew up. Construction succeeded and the
    failure surfaced far from its cause. Now: if it freezes, it hashes."""
    from decimal import Decimal

    for bad in ({"x": Decimal("1.2")}, {"x": {1, 2}}, {"x": float("nan")}, {1: "a"}):
        with pytest.raises(NotCanonicalData):
            freeze(bad)
    freeze({"a": [{"b": 1}], "c": None, "d": 1.5})  # legitimately encodable


def test_canonical_asset_cannot_lie_about_its_rate() -> None:
    """A boolean the caller asserts is worthless: an asset could claim to be
    canonical at 44.1 kHz and every index derived from it would be ~8.8% wrong."""
    with pytest.raises(ValueError):
        Asset(
            id="a",
            content_hash="h",
            media_type="audio/wav",
            storage_uri="s3://x",
            sample_rate=44_100,
            is_canonical=True,
        )
    with pytest.raises(ValueError):
        Asset(
            id="a",
            content_hash="h",
            media_type="audio/wav",
            storage_uri="s3://x",
            sample_rate=48_000,
            is_canonical=True,  # no duration or channels
        )


def test_a_generation_output_is_a_root() -> None:
    """`consumed - produced` missed the output of a zero-input operation, which
    has no parents and is a root by definition."""
    g = LineageGraph(
        [
            TransformOperation(
                id="op", type="music.transform.generate", inputs=(), output_version_id="v1"
            )
        ]
    )
    assert g.roots() == {"v1"}


def test_every_required_metric_gates_not_just_the_ranking_one() -> None:
    """An alignment run with 10 ms boundary error, a 100% failure rate and 0%
    unit coverage used to pass, because only the primary metric was evaluated."""
    manifest = DatasetManifest(
        "d", "v1", tuple(ManifestEntry(f"i{i}", f"h{i}", f"s3://{i}") for i in range(20))
    )
    run = EvalRun(spec=specs.ALIGNMENT, candidate="p", manifest=manifest)
    run = dataclasses.replace(
        run,
        objective=(
            ObjectiveMeasure("i0", "boundary_mae_ms", 10.0),
            ObjectiveMeasure("i0", "failure_rate", 1.0),
            ObjectiveMeasure("i0", "unit_coverage", 0.0),
        ),
    )
    result = run.evaluate()
    assert not result.passed
    assert any("failure_rate" in f for f in result.failures)
    assert len(result.metric_results) == 3


def test_a_tone_deaf_synthetic_voice_cannot_pass_on_intelligibility() -> None:
    """In speech a wrong tone is a different word, so tone_error_rate is
    required -- a 5/5 intelligibility score must not carry a 100% tone error."""
    manifest = DatasetManifest(
        "d", "v1", tuple(ManifestEntry(f"i{i}", f"h{i}", f"s3://{i}") for i in range(20))
    )
    run = EvalRun(spec=specs.SYNTHETIC_INTELLIGIBILITY, candidate="tts", manifest=manifest)
    run = dataclasses.replace(
        run,
        ratings=tuple(
            Rating(f"i{i}", f"r{k}", "intelligibility", 5.0) for i in range(20) for k in range(3)
        ),
        objective=tuple(ObjectiveMeasure(f"i{i}", "tone_error_rate", 1.0) for i in range(20)),
    )
    result = run.evaluate()
    assert not result.passed
    assert any("tone_error_rate" in f for f in result.failures)


def test_one_rater_submitting_three_times_is_not_a_panel() -> None:
    """Scores were collapsed to a list per item, losing rater_id, so len() was
    mistaken for a headcount."""
    manifest = DatasetManifest(
        "d", "v1", tuple(ManifestEntry(f"i{i}", f"h{i}", f"s3://{i}") for i in range(10))
    )
    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=manifest)
    run = dataclasses.replace(
        run,
        ratings=tuple(
            Rating(f"i{i}", "bob", "actionability", 5.0) for i in range(10) for _ in range(3)
        ),
    )
    result = run.evaluate()
    assert not result.passed
    assert any("duplicate" in f for f in result.failures)
    assert any("unique rater" in f for f in result.failures)


def test_ratings_for_items_outside_the_manifest_are_rejected() -> None:
    manifest = DatasetManifest("d", "v1", (ManifestEntry("i0", "h", "s3://0"),))
    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=manifest)
    run = dataclasses.replace(run, ratings=(Rating("ghost", "r1", "actionability", 5.0),))
    assert any("not in the manifest" in f for f in run.evaluate().failures)


def test_thresholds_are_a_data_product_and_cannot_be_edited_in_place() -> None:
    evidence = _passed_evidence()
    policy = DiagnosticPolicy(
        version="t",
        source_evidence=evidence,
        source_requirement=_requirement(evidence),
        min_confidence={"mix.x": 0.8},
    )
    with pytest.raises(TypeError):
        policy.min_confidence["mix.x"] = 0.0


def test_deterministic_does_not_mean_worth_saying() -> None:
    """Spectral centroid is exactly computable. That is no reason to tell a
    songwriter their song is wrong because of it."""
    policy = DiagnosticPolicy.phase_one()
    assert policy.permits(Measurement(-11.2, Validity.VALID, "LUFS"), "mix.lufs")
    assert not policy.permits(Measurement(1234.0, Validity.VALID, "Hz"), "mix.spectral_centroid")


def test_gap_refuses_to_subtract_across_units() -> None:
    """-10 LUFS minus -12 dB is not 2 of anything."""

    def fp(unit: str, value: float) -> Fingerprint:
        return Fingerprint(
            provenance=FingerprintProvenance(
                input_audio_hash="h",
                preprocessing_version="canonical_v1",
                metric_extractors={"mix.lufs": "loudness@1"},
                metric_weight_hashes={},
                extractor_config_hash="c",
                computed_at="t",
            ),
            mix={"lufs": Measurement(value, Validity.VALID, unit)},
        )

    with pytest.raises(UnitMismatch):
        compare(fp("LUFS", -10.0), fp("dB", -12.0))


def test_metric_provenance_is_not_overwritten_by_the_next_extractor() -> None:
    """Layer-level provenance made the fingerprint claim the separator computed
    LUFS. Provenance that is wrong is worse than provenance that is missing."""
    from burmese_music.fingerprint import FingerprintBuilder

    fp = (
        FingerprintBuilder("h", "canonical_v1")
        .add("mix", {"lufs": Measurement(-11.2, Validity.VALID, "LUFS")}, extractor="loudness@1")
        .add(
            "mix",
            {
                "vocal_to_inst_db": Measurement(
                    2.1, Validity.DERIVED, "dB", derived_from=("separation",)
                )
            },
            extractor="separation@2",
        )
        .build()
    )
    assert fp.provenance.extractor_for("mix.lufs") == "loudness@1"
    assert fp.provenance.extractor_for("mix.vocal_to_inst_db") == "separation@2"


def test_metric_comparability_is_decided_per_metric() -> None:
    """Requiring every extractor to match would strand every old reference on
    upgrade; ignoring extractors entirely compares numbers that do not compare."""
    from burmese_music.fingerprint import FingerprintBuilder

    def fp(loud: str, sep: str) -> Fingerprint:
        return (
            FingerprintBuilder("h", "canonical_v1")
            .add("mix", {"lufs": Measurement(-11.2, Validity.VALID, "LUFS")}, extractor=loud)
            .add(
                "mix",
                {
                    "vocal_to_inst_db": Measurement(
                        2.1, Validity.DERIVED, "dB", derived_from=("separation",)
                    )
                },
                extractor=sep,
            )
            .build()
        )

    a, b = fp("meter-a@1", "sep-a@1"), fp("meter-b@2", "sep-b@2")
    ok, _ = a.metric_comparable_with(b, "mix", "lufs")
    assert ok  # standardised family
    ok, why = a.metric_comparable_with(b, "mix", "vocal_to_inst_db")
    assert not ok and "does not compare" in why


def test_instrumental_is_not_the_other_stem() -> None:
    """Three stems at -3 dB sum to about +1.77 dB. Using `other` alone reports
    +3 dB where the true ratio is about -1.77 dB -- enough to invert the
    diagnosis."""
    from burmese_music.analysis.mix import sum_stem_db

    assert sum_stem_db([-3.0, -3.0, -3.0]) == pytest.approx(1.771, abs=1e-3)
    naive, correct = 0.0 - (-3.0), 0.0 - sum_stem_db([-3.0, -3.0, -3.0])
    assert abs(naive - correct) > 4.0


def test_a_conflicting_profile_binding_fails_loudly() -> None:
    """Silent overwrite means whichever module imported last wins, and the
    winner depends on import order."""
    from audio_kernel import ConflictingBinding, ProviderBinding, separation_registry

    current = separation_registry.resolve("vocal_clean")
    separation_registry.register(current)  # idempotent
    with pytest.raises(ConflictingBinding):
        separation_registry.register(ProviderBinding("vocal_clean", "some-other-impl", "x"))


def test_evidence_hash_detects_a_fabricated_claim() -> None:
    """Four places carried a claim of validation as a free-form string. Evidence
    cannot make fabrication impossible in Python, but it makes it auditable."""
    spec_hash = content_hash({"schema": "test-spec/v1", "spec_id": "spec"})
    dataset_hash = content_hash({"schema": "test-dataset/v1", "name": "dataset"})
    results = {
        "schema": "test-result/v1",
        "spec_id": "spec",
        "spec_hash": spec_hash,
        "candidate": "cand",
        "passed": True,
        "metric_results": [{"metric": "intelligibility", "value": 4.3}],
    }
    run_payload = {
        "schema": "test-run/v1",
        "spec_id": "spec",
        "spec_hash": spec_hash,
        "run_id": "run-1",
        "candidate": "cand",
        "dataset_hash": dataset_hash,
    }
    ev = Evidence.build(
        spec_id="spec",
        spec_hash=spec_hash,
        run_id="run-1",
        candidate="cand",
        dataset_hash=dataset_hash,
        results=results,
        passed=True,
        run_ref="fixtures/run-1.jsonl",
        run_payload=run_payload,
    )
    assert ev.verify(run_payload, results)
    assert not ev.verify(
        run_payload,
        {**results, "metric_results": [{"metric": "intelligibility", "value": 4.9}]},
    )
    assert not ev.verify({**run_payload, "run_id": "run-2"}, results)


# =============================================================================
# Round 4 counterexamples -- final hardening
# =============================================================================


def test_subjective_gate_weights_items_not_number_of_raters() -> None:
    """Extra reviewers on one flattering clip must not outweigh the dataset.

    Nine clips score 1/5, one scores 5/5. Giving the good clip 100 unique raters
    used to push the global rating-weighted mean above the 3.5 gate.
    """
    manifest = _manifest(10)
    run = EvalRun(spec=specs.DIAGNOSIS_USEFULNESS, candidate="c", manifest=manifest)
    ratings: list[Rating] = []
    for i in range(10):
        score = 5.0 if i == 0 else 1.0
        count = 100 if i == 0 else 3
        ratings.extend(Rating(f"i{i}", f"r{i}_{k}", "actionability", score) for k in range(count))
    run = dataclasses.replace(run, ratings=tuple(ratings))
    assert run.value("actionability") == pytest.approx(1.4)
    assert not run.evaluate().passed


def test_eval_rejects_values_outside_metric_domain() -> None:
    """Negative failure rates and >100% coverage are not excellent results."""
    run = EvalRun(spec=specs.ALIGNMENT, candidate="c", manifest=_manifest(10))
    run = dataclasses.replace(
        run,
        objective=tuple(
            obs
            for i in range(10)
            for obs in (
                ObjectiveMeasure(f"i{i}", "boundary_mae_ms", -1.0),
                ObjectiveMeasure(f"i{i}", "failure_rate", -1.0),
                ObjectiveMeasure(f"i{i}", "unit_coverage", 2.0),
            )
        ),
    )
    result = run.evaluate()
    assert not result.passed
    assert any("outside the declared valid range" in f for f in result.failures)


def test_eval_spec_cannot_weaken_itself_with_invalid_requirements() -> None:
    with pytest.raises(ValueError):
        MetricSpec(
            "x",
            MetricSource.OBJECTIVE,
            MetricDirection.HIGHER_IS_BETTER,
            1.0,
            min_item_coverage=-1.0,
        )
    with pytest.raises(ValueError):
        EvalGate(minimum_total_items=0)
    metric = MetricSpec("x", MetricSource.OBJECTIVE, MetricDirection.HIGHER_IS_BETTER, 1.0)
    with pytest.raises(ValueError):
        EvalSpec("s", "m.jsonl", (metric, metric), EvalGate(1, "x"), _TEST_PROTOCOL)
    with pytest.raises(ValueError):
        EvalSpec("s", "m.jsonl", (metric,), EvalGate(1, "missing"), _TEST_PROTOCOL)


def test_manifest_item_ids_are_unique_and_split_affects_identity() -> None:
    with pytest.raises(ValueError):
        DatasetManifest(
            "d",
            "v1",
            (ManifestEntry("i", "h1", "s3://1"), ManifestEntry("i", "h2", "s3://2")),
        )
    a = DatasetManifest("d", "v1", (ManifestEntry("i", "h", "s3://1", split="eval"),))
    b = DatasetManifest("d", "v1", (ManifestEntry("i", "h", "s3://1", split="train"),))
    assert a.dataset_hash != b.dataset_hash


def test_synthetic_approval_requires_the_right_eval_spec_and_candidate() -> None:
    key = _use_key("prov-eval", use_case="guide")
    with pytest.raises(SyntheticVoiceRefused):
        voice_policy.approve(key, _passed_evidence("diagnosis-usefulness-v1", key.eval_candidate))
    with pytest.raises(SyntheticVoiceRefused):
        voice_policy.approve(
            key,
            _passed_evidence(key.expected_eval_spec_id, "another/model@checkpoint+generic_tts"),
        )
    with pytest.raises(SyntheticVoiceRefused, match="spec_hash"):
        voice_policy.approve(
            key,
            _fixture_evidence(
                key.expected_eval_spec_id,
                key.eval_candidate,
                "wrong-spec-run",
                passed=True,
                run_ref="fixtures/wrong-spec-run.jsonl",
                spec_hash=content_hash({"same_id": "relaxed rules"}),
            ),
        )


def test_synthetic_request_language_and_returned_binding_must_match_approval() -> None:
    key = _use_key("prov-binding", use_case="guide")
    voice_policy.approve(key, _voice_evidence(key))

    class Provider:
        def __init__(
            self,
            binding: SyntheticVoiceBinding,
            returned_binding: SyntheticVoiceBinding,
        ) -> None:
            self.binding = binding
            self.returned_binding = returned_binding

        def synthesise(self, request):
            return SyntheticVoiceResult("s3://x", "h", self.returned_binding)

    with pytest.raises(SyntheticVoiceRefused):
        synthesise(
            Provider(key.binding, key.binding),
            key,
            SyntheticVoiceRequest("hello", "generic", "en", "project"),
        )

    wrong = SyntheticVoiceBinding("prov-binding", "m2", "c2", VoiceMode.GENERIC_TTS)
    with pytest.raises(SyntheticVoiceRefused):
        synthesise(
            Provider(key.binding, wrong),
            key,
            SyntheticVoiceRequest("မင်္ဂလာပါ", "generic", "my", "project"),
        )


def test_full_provider_binding_is_checked_before_external_execution() -> None:
    key = _use_key("prov-preflight", use_case="guide")
    voice_policy.approve(key, _voice_evidence(key))

    class WrongCheckpoint:
        binding = SyntheticVoiceBinding(
            key.binding.provider_id,
            key.binding.model,
            "unapproved-checkpoint",
            key.binding.mode,
        )
        called = False

        def synthesise(self, request):
            self.called = True
            return SyntheticVoiceResult("s3://x", "h", self.binding)

    provider = WrongCheckpoint()
    with pytest.raises(SyntheticVoiceRefused, match="before execution"):
        synthesise(
            provider,
            key,
            SyntheticVoiceRequest("text", "generic", "my", "project"),
        )
    assert not provider.called


def test_clone_licence_must_belong_to_the_requested_voice() -> None:
    from datetime import date

    from burmese_music.domain import PerformerLicence, PerformerLicenceKind

    key = _use_key("prov-clone", VoiceMode.CLONE, "backing")
    voice_policy.approve(key, _voice_evidence(key))

    class Provider:
        binding = key.binding

        def synthesise(self, request):
            return SyntheticVoiceResult("s3://x", "h", key.binding)

    alice = PerformerLicence(
        "lic-a", "alice", PerformerLicenceKind.CLONE, "project", date(2026, 1, 1)
    )
    with pytest.raises(SyntheticVoiceRefused):
        synthesise(
            Provider(),
            key,
            SyntheticVoiceRequest("t", "bob", "my", "project"),
            licences=[alice],
            on=date(2026, 8, 26),
        )


def test_clone_licence_does_not_transfer_across_projects() -> None:
    from datetime import date

    from burmese_music.domain import PerformerLicence, PerformerLicenceKind

    key = _use_key("prov-project", VoiceMode.CLONE, "backing")
    voice_policy.approve(key, _voice_evidence(key))

    class Provider:
        binding = key.binding
        called = False

        def synthesise(self, request):
            self.called = True
            return SyntheticVoiceResult("s3://x", "h", key.binding)

    provider = Provider()
    licence = PerformerLicence(
        "lic-project-a",
        "alice",
        PerformerLicenceKind.CLONE,
        "project-a",
        date(2026, 1, 1),
    )
    with pytest.raises(SyntheticVoiceRefused, match="cross-project"):
        synthesise(
            provider,
            key,
            SyntheticVoiceRequest("t", "alice", "my", "project-b"),
            licences=[licence],
            on=date(2026, 8, 26),
        )
    assert not provider.called


def test_incompatible_metric_provenance_is_not_subtracted() -> None:
    def fp(extractor: str) -> Fingerprint:
        return Fingerprint(
            provenance=FingerprintProvenance(
                input_audio_hash="h",
                preprocessing_version="canonical_v1",
                metric_extractors={"mix.vocal_to_inst_db": extractor},
                metric_weight_hashes={},
                extractor_config_hash="c",
                computed_at="t",
            ),
            mix={
                "vocal_to_inst_db": Measurement(
                    1.0, Validity.DERIVED, "dB", derived_from=("separation",)
                )
            },
        )

    assert fp("sep-a").metric_comparable_with(fp("sep-b"), "mix", "vocal_to_inst_db")[0] is False
    assert compare(fp("sep-a"), fp("sep-b")) == []


def test_missing_metric_provenance_is_not_treated_as_same_extractor() -> None:
    fp = Fingerprint(
        provenance=FingerprintProvenance("h", "canonical_v1", {}, {}, "c", "t"),
        mix={"x": Measurement(1.0, Validity.VALID)},
    )
    ok, why = fp.metric_comparable_with(fp, "mix", "x")
    assert not ok and "missing extractor provenance" in why


def test_generation_result_rejects_ambiguous_candidate_identity() -> None:
    asset = GeneratedAsset("s3://x", "h", "audio.master", 48_000, 48_000)
    with pytest.raises(ValueError):
        GenerationCandidate(0, ())
    c = GenerationCandidate(0, (asset,))
    with pytest.raises(ValueError):
        GenerationResult((c, c), provenance=None)  # type: ignore[arg-type]


def test_calibrated_policy_requires_passed_evidence() -> None:
    with pytest.raises(MissingEvidence):
        DiagnosticPolicy(version="cal-v1", min_confidence={"mix.x": 0.8})


def test_policy_and_calibration_reject_unrelated_passed_evidence() -> None:
    expected = _passed_evidence("diagnostic-calibration-v1", "threshold-set-v1", "expected")
    unrelated = _passed_evidence("unrelated-benchmark-v1", "other-candidate", "unrelated")
    requirement = _requirement(expected)

    with pytest.raises(MissingEvidence, match="exact requirement"):
        DiagnosticPolicy(
            version="cal-v1",
            source_evidence=unrelated,
            source_requirement=requirement,
            min_confidence={"mix.x": 0.8},
        )
    with pytest.raises(MissingEvidence, match="exact requirement"):
        Calibration(
            version="thresholds-v1",
            source_evidence=unrelated,
            source_requirement=requirement,
            sample_size=10,
        )

    calibration = Calibration(
        version="thresholds-v1",
        source_evidence=expected,
        source_requirement=requirement,
        sample_size=10,
    )
    assert calibration.source_evidence is expected


def test_profile_replacement_requires_benchmark_evidence() -> None:
    from audio_kernel import PENDING_BENCHMARK, ProfileRegistry, ProviderBinding

    reg = ProfileRegistry("test")
    reg.register(ProviderBinding("p", PENDING_BENCHMARK, PENDING_BENCHMARK))
    with pytest.raises(MissingEvidence):
        reg.replace(ProviderBinding("p", "impl", "checkpoint"))
    candidate = ProviderBinding.candidate_for("test", "p", "impl", "checkpoint")
    ev = _passed_evidence("separator-benchmark-v1", candidate)
    unrelated = _passed_evidence("other-benchmark-v1", candidate, "wrong-run")
    requirement = _requirement(ev)
    with pytest.raises(MissingEvidence, match="spec_id"):
        reg.replace(
            ProviderBinding(
                "p",
                "impl",
                "checkpoint",
                benchmark_evidence=unrelated,
                benchmark_requirement=requirement,
            )
        )
    reg.replace(
        ProviderBinding(
            "p",
            "impl",
            "checkpoint",
            benchmark_evidence=ev,
            benchmark_requirement=requirement,
        )
    )
    assert reg.resolve("p").benchmark_evidence is ev

    other_kind = ProfileRegistry("other-kind")
    with pytest.raises(MissingEvidence, match="registry binding"):
        other_kind.register(
            ProviderBinding(
                "p",
                "impl",
                "checkpoint",
                benchmark_evidence=ev,
                benchmark_requirement=requirement,
            )
        )


def test_eval_threshold_must_live_inside_metric_domain() -> None:
    with pytest.raises(ValueError):
        MetricSpec(
            "failure_rate",
            MetricSource.OBJECTIVE,
            MetricDirection.LOWER_IS_BETTER,
            2.0,
            valid_min=0.0,
            valid_max=1.0,
        )


def test_rank_refuses_different_dataset_identities() -> None:
    from eval_harness import rank

    a = EvalRun(spec=specs.ALIGNMENT, candidate="a", manifest=_manifest(10))
    b_manifest = DatasetManifest(
        "diagnosis",
        "v2",
        tuple(ManifestEntry(f"i{i}", f"other{i}", f"s3://other/{i}") for i in range(10)),
    )
    b = EvalRun(spec=specs.ALIGNMENT, candidate="b", manifest=b_manifest)
    with pytest.raises(ValueError):
        rank([a, b])


def test_rank_refuses_same_spec_id_with_different_rules() -> None:
    from eval_harness import rank

    manifest = _manifest(20)
    original = specs.ALIGNMENT
    changed_metric = dataclasses.replace(original.metrics[0], pass_threshold=30.0)
    changed = dataclasses.replace(
        original,
        metrics=(changed_metric, *original.metrics[1:]),
    )
    assert changed.id == original.id
    assert changed.spec_hash != original.spec_hash

    with pytest.raises(ValueError, match="different EvalSpec definitions"):
        rank(
            [
                EvalRun(spec=original, candidate="a", manifest=manifest),
                EvalRun(spec=changed, candidate="b", manifest=manifest),
            ]
        )
