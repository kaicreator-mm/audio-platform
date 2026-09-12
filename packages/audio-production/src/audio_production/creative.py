"""P3 creative semantics: structured alternatives, not one-shot prose."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from audio_harness.contracts import assert_canonical_data


class CreativeDomain(StrEnum):
    ARRANGEMENT = "arrangement"
    COMPOSITION = "composition"
    SOUND_DESIGN = "sound_design"


@dataclass(frozen=True, slots=True)
class CreativeAlternative:
    alternative_id: str
    domain: CreativeDomain
    intent: str
    structured_changes: Mapping[str, object]
    novelty_tags: tuple[str, ...] = ()
    rule_exceptions: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.alternative_id or not self.intent:
            raise ValueError("alternative_id and intent are required")
        assert_canonical_data(self.structured_changes, "creative.structured_changes")
        object.__setattr__(self, "structured_changes", dict(self.structured_changes))


@dataclass(frozen=True, slots=True)
class CreativePlan:
    plan_id: str
    goal: str
    alternatives: tuple[CreativeAlternative, ...]
    selected_alternative_id: str | None = None
    anti_homogenization_notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.plan_id or not self.goal or not self.alternatives:
            raise ValueError("creative plan requires plan_id, goal and alternatives")
        ids = {item.alternative_id for item in self.alternatives}
        if len(ids) != len(self.alternatives):
            raise ValueError("creative alternative ids must be unique")
        if self.selected_alternative_id is not None and self.selected_alternative_id not in ids:
            raise ValueError("selected alternative does not exist")


def diversity_score(plan: CreativePlan) -> float:
    """Simple regression metric: unique novelty tags per alternative.

    It is deliberately not an artistic quality score; it only catches the
    mechanical failure mode where all alternatives collapse to the same tags.
    """

    tag_sets = [frozenset(item.novelty_tags) for item in plan.alternatives]
    if len(tag_sets) <= 1:
        return 0.0
    unique = len(set(tag_sets))
    return unique / len(tag_sets)


__all__ = [
    "CreativeAlternative",
    "CreativeDomain",
    "CreativePlan",
    "diversity_score",
]
