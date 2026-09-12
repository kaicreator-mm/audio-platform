"""Specs for the three phase-0 spikes.

Each gate differs because each question differs. Every metric here is
`required`, so the gate cannot be satisfied by the flattering one alone.
"""

from __future__ import annotations

from .runner import EvalGate, EvalProtocol, EvalSpec, MetricDirection, MetricSource, MetricSpec

# The project's stop condition. If local musicians say the suggestions are not
# usable, the product premise is wrong and nothing downstream matters.
DIAGNOSIS_USEFULNESS = EvalSpec(
    id="diagnosis-usefulness-v1",
    dataset_manifest="eval/burmese-music/manifests/diagnosis-v1.jsonl",
    metrics=(
        MetricSpec(
            "actionability",
            MetricSource.SUBJECTIVE,
            MetricDirection.HIGHER_IS_BETTER,
            3.5,
            min_item_coverage=0.95,
            min_unique_raters_per_item=3,
            max_disagreement=1.2,
            valid_min=1.0,
            valid_max=5.0,
        ),
    ),
    gate=EvalGate(minimum_total_items=10, ranking_metric="actionability"),
    protocol=EvalProtocol("eval/burmese-music/protocols/diagnosis-usefulness-v1.json"),
)

# Objective throughout: a mean opinion score would be meaningless here.
ALIGNMENT = EvalSpec(
    id="alignment-burmese-sung-v1",
    dataset_manifest="eval/burmese-music/manifests/alignment-v1.jsonl",
    metrics=(
        MetricSpec(
            "boundary_mae_ms",
            MetricSource.OBJECTIVE,
            MetricDirection.LOWER_IS_BETTER,
            80.0,
            valid_min=0.0,
        ),
        MetricSpec(
            "failure_rate",
            MetricSource.OBJECTIVE,
            MetricDirection.LOWER_IS_BETTER,
            0.10,
            valid_min=0.0,
            valid_max=1.0,
        ),
        MetricSpec(
            "unit_coverage",
            MetricSource.OBJECTIVE,
            MetricDirection.HIGHER_IS_BETTER,
            0.95,
            valid_min=0.0,
            valid_max=1.0,
        ),
    ),
    gate=EvalGate(minimum_total_items=10, ranking_metric="boundary_mae_ms"),
    protocol=EvalProtocol("eval/burmese-music/protocols/alignment-burmese-sung-v1.json"),
)

# Shares clips and raters with ALIGNMENT, so the cost overlaps (ADR-0006).
# tone_error_rate is required: a synthetic voice that gets every Burmese tone
# wrong must not pass on intelligibility alone -- in speech a wrong tone is a
# different word.
SYNTHETIC_INTELLIGIBILITY = EvalSpec(
    id="synthetic-intelligibility-my-v1",
    dataset_manifest="eval/burmese-music/manifests/tts-intelligibility-v1.jsonl",
    metrics=(
        MetricSpec(
            "intelligibility",
            MetricSource.SUBJECTIVE,
            MetricDirection.HIGHER_IS_BETTER,
            4.0,
            min_item_coverage=0.95,
            min_unique_raters_per_item=3,
            max_disagreement=1.0,
            valid_min=1.0,
            valid_max=5.0,
        ),
        MetricSpec(
            "tone_error_rate",
            MetricSource.OBJECTIVE,
            MetricDirection.LOWER_IS_BETTER,
            0.05,
            valid_min=0.0,
            valid_max=1.0,
        ),
    ),
    gate=EvalGate(minimum_total_items=20, ranking_metric="intelligibility"),
    protocol=EvalProtocol("eval/burmese-music/protocols/synthetic-intelligibility-my-v1.json"),
)

ALL = (DIAGNOSIS_USEFULNESS, ALIGNMENT, SYNTHETIC_INTELLIGIBILITY)


def for_id(spec_id: str) -> EvalSpec | None:
    """Return the checked-in spec with this stable identifier, if declared."""
    return next((spec for spec in ALL if spec.id == spec_id), None)
