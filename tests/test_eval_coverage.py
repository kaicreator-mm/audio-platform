from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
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

ROOT = Path(__file__).resolve().parents[1]
_TEST_PROTOCOL = load_protocol("tests/fixtures/eval-protocol-v1.json", root=ROOT)


def _manifest() -> DatasetManifest:
    return DatasetManifest(
        name="coverage-fixture",
        version="v1",
        entries=tuple(
            ManifestEntry(item_id=f"item-{i}", audio_hash=f"audio-{i}", storage_ref=f"ref/{i}")
            for i in range(1, 5)
        ),
    )


def test_coverage_reports_observed_and_qualified_items() -> None:
    spec = EvalSpec(
        id="coverage-v1",
        dataset_manifest="fixture.jsonl",
        metrics=(
            MetricSpec(
                "useful",
                MetricSource.SUBJECTIVE,
                MetricDirection.HIGHER_IS_BETTER,
                3.0,
                min_item_coverage=0.5,
                min_unique_raters_per_item=2,
                valid_min=1.0,
                valid_max=5.0,
            ),
        ),
        gate=EvalGate(minimum_total_items=1),
        protocol=_TEST_PROTOCOL,
    )
    run = EvalRun(
        spec=spec,
        candidate="fixture-candidate",
        manifest=_manifest(),
        run_id="coverage-run",
        ratings=[
            Rating("item-1", "rater-a", "useful", 4.0),
            Rating("item-1", "rater-b", "useful", 4.0),
            Rating("item-2", "rater-a", "useful", 4.0),
        ],
    )

    report = run.coverage()
    metric = report.metric("useful")
    assert metric is not None
    assert report.spec_id == spec.id
    assert report.candidate == run.candidate
    assert report.dataset_hash == run.manifest.dataset_hash
    assert metric.observed_items == 2
    assert metric.qualified_items == 1
    assert metric.observed_item_coverage == 0.5
    assert metric.item_coverage == 0.25
    assert metric.qualified_item_coverage == 0.25
    assert metric.minimum_observations == 0
    assert [(p.item_id, p.observed, p.required) for p in metric.pending_items] == [
        ("item-2", 1, 2),
        ("item-3", 0, 2),
        ("item-4", 0, 2),
    ]
    assert not metric.complete


def test_objective_coverage_requires_one_measure_per_item() -> None:
    spec = EvalSpec(
        id="objective-coverage-v1",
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
        gate=EvalGate(minimum_total_items=1),
        protocol=_TEST_PROTOCOL,
    )
    run = EvalRun(
        spec=spec,
        candidate="fixture-candidate",
        manifest=_manifest(),
        run_id="objective-run",
        objective=[
            ObjectiveMeasure("item-1", "error", 0.1),
            ObjectiveMeasure("item-3", "error", 0.2),
        ],
    )

    metric = run.coverage().metrics[0]
    assert metric.required_observations_per_item == 1
    assert metric.observed_items == 2
    assert metric.qualified_items == 2
    assert [p.item_id for p in metric.pending_items] == ["item-2", "item-4"]


def test_integrity_rejects_unknown_and_wrong_source_metrics() -> None:
    spec = EvalSpec(
        id="integrity-v1",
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
        gate=EvalGate(minimum_total_items=1),
        protocol=_TEST_PROTOCOL,
    )
    run = EvalRun(
        spec=spec,
        candidate="fixture-candidate",
        manifest=_manifest(),
        run_id="integrity-run",
        ratings=[Rating("item-1", "rater-a", "error", 1.0)],
        objective=[ObjectiveMeasure("item-2", "unknown", 0.0)],
    )

    failures = run.integrity_failures()
    assert any("objective metric" in failure for failure in failures)
    assert any("undeclared metric" in failure for failure in failures)
    assert not run.evaluate().passed


def test_declared_95_percent_coverage_does_not_silently_require_100_percent() -> None:
    manifest = DatasetManifest(
        name="nineteen-of-twenty",
        version="v1",
        entries=tuple(
            ManifestEntry(f"item-{i:02d}", f"audio-{i:02d}", f"fixture/{i:02d}.wav")
            for i in range(20)
        ),
    )
    run = EvalRun(
        spec=replace(specs.SYNTHETIC_INTELLIGIBILITY, protocol=_TEST_PROTOCOL),
        candidate="candidate",
        manifest=manifest,
        run_id="nineteen-qualified",
        ratings=[
            Rating(f"item-{i:02d}", f"rater-{rater}", "intelligibility", 4.5)
            for i in range(19)
            for rater in range(3)
        ],
        objective=[ObjectiveMeasure(f"item-{i:02d}", "tone_error_rate", 0.0) for i in range(20)],
    )

    result = run.evaluate()
    metric = run.coverage().metric("intelligibility")
    assert metric is not None
    assert metric.item_coverage == 0.95
    assert result.passed


def test_under_reviewed_items_cannot_move_the_aggregate() -> None:
    spec = EvalSpec(
        id="qualified-value-v1",
        dataset_manifest="fixture.jsonl",
        metrics=(
            MetricSpec(
                "useful",
                MetricSource.SUBJECTIVE,
                MetricDirection.HIGHER_IS_BETTER,
                3.5,
                min_item_coverage=0.75,
                min_unique_raters_per_item=2,
                valid_min=1.0,
                valid_max=5.0,
            ),
        ),
        gate=EvalGate(minimum_total_items=4),
        protocol=_TEST_PROTOCOL,
    )
    run = EvalRun(
        spec=spec,
        candidate="candidate",
        manifest=_manifest(),
        run_id="qualified-value",
        ratings=[
            *(
                Rating(f"item-{item}", f"rater-{rater}", "useful", 3.4)
                for item in range(1, 4)
                for rater in range(2)
            ),
            Rating("item-4", "rater-0", "useful", 5.0),
        ],
    )

    assert run.coverage().metrics[0].item_coverage == 0.75
    assert run.value("useful") == 3.4
    assert not run.evaluate().passed


def test_run_rejects_manifest_rows_from_another_split() -> None:
    spec = EvalSpec(
        id="split-v1",
        dataset_manifest="fixture.jsonl",
        metrics=(
            MetricSpec(
                "error",
                MetricSource.OBJECTIVE,
                MetricDirection.LOWER_IS_BETTER,
                1.0,
            ),
        ),
        gate=EvalGate(minimum_total_items=1),
        protocol=_TEST_PROTOCOL,
        dataset_split="eval",
    )
    manifest = DatasetManifest(
        "mixed",
        "v1",
        (
            ManifestEntry("eval-item", "audio-1", "fixtures/1.wav", split="eval"),
            ManifestEntry("train-item", "audio-2", "fixtures/2.wav", split="train"),
        ),
    )

    with pytest.raises(ValueError, match="manifest contains split"):
        EvalRun(spec=spec, candidate="candidate", manifest=manifest)
