from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest
from eval_harness import (
    DatasetManifest,
    EvalGate,
    EvalProtocol,
    EvalRun,
    EvalSpec,
    ManifestEntry,
    MetricDirection,
    MetricSource,
    MetricSpec,
    ObjectiveMeasure,
    Rating,
    load_protocol,
)
from media_core import EVIDENCE_SCHEMA, Evidence, MissingEvidence

ROOT = Path(__file__).resolve().parents[1]
_TEST_PROTOCOL = load_protocol("tests/fixtures/eval-protocol-v1.json", root=ROOT)


def _run(*, value: float = 0.1) -> EvalRun:
    manifest = DatasetManifest(
        name="evidence-fixture",
        version="v1",
        entries=(
            ManifestEntry("item-1", "audio-1", "fixture/item-1.wav"),
            ManifestEntry("item-2", "audio-2", "fixture/item-2.wav"),
        ),
    )
    spec = EvalSpec(
        id="evidence-v1",
        dataset_manifest="fixture.jsonl",
        metrics=(
            MetricSpec(
                "error",
                MetricSource.OBJECTIVE,
                MetricDirection.LOWER_IS_BETTER,
                1.0,
                valid_min=0.0,
            ),
        ),
        gate=EvalGate(minimum_total_items=2, ranking_metric="error"),
        protocol=_TEST_PROTOCOL,
    )
    return EvalRun(
        spec=spec,
        candidate="candidate-a",
        manifest=manifest,
        run_id="run-evidence",
        objective=[
            ObjectiveMeasure("item-1", "error", value),
            ObjectiveMeasure("item-2", "error", value),
        ],
    )


def test_evidence_binds_raw_run_and_complete_result() -> None:
    run = _run()
    result = run.evaluate()
    evidence = run.as_evidence("runs/evidence-v1.jsonl")

    assert result.passed
    assert evidence.schema == EVIDENCE_SCHEMA
    assert evidence.spec_hash == run.spec.spec_hash
    assert evidence.run_ref == "runs/evidence-v1.jsonl"
    assert evidence.run_hash == run.run_hash
    assert evidence.result_hash == result.result_hash
    assert evidence.verify(run.canonical_payload(), result.canonical_payload())
    assert not evidence.verify(run.canonical_payload(), {"schema": "tampered"})

    with pytest.raises(ValueError, match="unsupported Evidence schema"):
        replace(evidence, schema="apx.evidence/v999")


def test_failed_run_and_result_only_path_cannot_create_evidence() -> None:
    run = _run(value=2.0)
    with pytest.raises(MissingEvidence, match="failed run"):
        run.as_evidence("runs/failed.jsonl")

    assert not hasattr(run.evaluate(), "as_evidence")


def test_pending_human_protocol_blocks_pass_and_evidence() -> None:
    run = _run()
    draft_spec = replace(
        run.spec,
        protocol=EvalProtocol("eval/protocols/pending.json"),
    )
    draft_run = replace(run, spec=draft_spec)

    result = draft_run.evaluate()
    assert not result.passed
    assert any("no loaded reviewed content" in failure for failure in result.failures)
    with pytest.raises(MissingEvidence, match="failed run"):
        draft_run.as_evidence("runs/draft.jsonl")


def test_protocol_content_and_split_are_part_of_spec_identity(tmp_path) -> None:
    spec = _run().spec
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_root.mkdir()
    second_root.mkdir()
    ref = "same-protocol.json"
    (first_root / ref).write_text('{"schema":"fixture/v1","anchor":1}', encoding="utf-8")
    (second_root / ref).write_text('{"schema":"fixture/v1","anchor":2}', encoding="utf-8")
    first = replace(spec, protocol=load_protocol(ref, root=first_root))
    second = replace(spec, protocol=load_protocol(ref, root=second_root))

    assert first.protocol.ref == second.protocol.ref
    assert first.protocol.protocol_hash != second.protocol.protocol_hash
    assert first.spec_hash != second.spec_hash
    assert replace(spec, dataset_split="holdout").spec_hash != spec.spec_hash


@pytest.mark.parametrize(
    "run_ref",
    [
        "C:/temp/run.jsonl",
        "../runs/run.jsonl",
        "file:///tmp/run.jsonl",
        "https://example.test/run.jsonl?signature=secret",
    ],
)
def test_evidence_ref_must_be_durable(run_ref: str) -> None:
    run = _run()
    with pytest.raises(ValueError, match="run_ref"):
        run.as_evidence(run_ref)


def test_eval_run_is_an_immutable_hash_snapshot() -> None:
    run = _run()
    initial_hash = run.run_hash

    with pytest.raises(FrozenInstanceError):
        run.objective = ()

    assert run.run_hash == initial_hash
    assert not hasattr(run, "evidence")


def test_evidence_build_rejects_identity_that_disagrees_with_payloads() -> None:
    run = _run()
    result = run.evaluate()

    with pytest.raises(ValueError, match="candidate"):
        Evidence.build(
            spec_id=run.spec.id,
            spec_hash=run.spec.spec_hash,
            run_id=run.run_id,
            candidate="different-candidate",
            dataset_hash=run.manifest.dataset_hash,
            results=result.canonical_payload(),
            passed=True,
            run_ref="runs/evidence-v1.jsonl",
            run_payload=run.canonical_payload(),
        )


def test_result_hash_is_independent_of_observation_input_order() -> None:
    base = _run(value=-1.0)
    run = replace(
        base,
        objective=(
            ObjectiveMeasure("item-1", "error", -1.0),
            ObjectiveMeasure("item-2", "error", -2.0),
        ),
    )
    reordered = replace(run, objective=tuple(reversed(run.objective)))

    assert run.run_hash == reordered.run_hash
    assert run.evaluate().result_hash == reordered.evaluate().result_hash


def test_invalid_duplicate_objective_rows_have_one_deterministic_identity() -> None:
    base = _run()
    duplicate_rows = (
        ObjectiveMeasure("item-1", "error", 0.2),
        ObjectiveMeasure("item-1", "error", 0.1),
        ObjectiveMeasure("item-2", "error", 0.1),
    )
    run = replace(base, objective=duplicate_rows)
    reversed_run = replace(base, objective=tuple(reversed(duplicate_rows)))

    assert any("duplicate" in failure for failure in run.integrity_failures())
    assert run.run_hash == reversed_run.run_hash
    assert run.evaluate().result_hash == reversed_run.evaluate().result_hash


def test_invalid_duplicate_rating_rows_have_one_deterministic_identity() -> None:
    manifest = DatasetManifest(
        "rating-duplicates",
        "v1",
        (ManifestEntry("item-1", "audio-1", "fixture/item-1.wav"),),
    )
    spec = EvalSpec(
        id="rating-duplicates-v1",
        dataset_manifest="fixture.jsonl",
        metrics=(
            MetricSpec(
                "useful",
                MetricSource.SUBJECTIVE,
                MetricDirection.HIGHER_IS_BETTER,
                3.0,
                min_unique_raters_per_item=1,
                valid_min=1.0,
                valid_max=5.0,
            ),
        ),
        gate=EvalGate(1),
        protocol=_TEST_PROTOCOL,
    )
    duplicate_rows = (
        Rating("item-1", "rater-1", "useful", 4.0, "later", "2026-02-01T00:00:00Z"),
        Rating("item-1", "rater-1", "useful", 2.0, None, "2026-01-01T00:00:00Z"),
    )
    run = EvalRun(spec, "candidate", manifest, "duplicate-ratings", duplicate_rows)
    reversed_run = replace(run, ratings=tuple(reversed(duplicate_rows)))

    assert any("duplicate" in failure for failure in run.integrity_failures())
    assert run.run_hash == reversed_run.run_hash
    assert run.evaluate().result_hash == reversed_run.evaluate().result_hash
