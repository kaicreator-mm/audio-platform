from __future__ import annotations

from audio_production import CreativeAlternative, CreativeDomain, CreativePlan, diversity_score


def test_p3_creative_plan_is_structured_and_diverse() -> None:
    plan = CreativePlan(
        plan_id="creative.1",
        goal="Create three contrasting chorus approaches",
        alternatives=(
            CreativeAlternative(
                "a",
                CreativeDomain.ARRANGEMENT,
                "Sparse first half then full-band lift",
                {"density": "sparse-to-full"},
                novelty_tags=("sparse", "lift"),
            ),
            CreativeAlternative(
                "b",
                CreativeDomain.ARRANGEMENT,
                "Percussion-led call-and-response",
                {"interaction": "call-response"},
                novelty_tags=("rhythmic", "call-response"),
            ),
            CreativeAlternative(
                "c",
                CreativeDomain.ARRANGEMENT,
                "Sustained pad with vocal counterline",
                {"texture": "pad-counterline"},
                novelty_tags=("ambient", "counterline"),
            ),
        ),
        anti_homogenization_notes=("preserve contrast across alternatives",),
    )
    assert len(plan.alternatives) == 3
    assert diversity_score(plan) > 0.5
