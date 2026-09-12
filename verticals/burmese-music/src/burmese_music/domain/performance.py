"""Performance sourcing -- recommendation, never routing.

ADR-0008 says the machine proposes and a human decides. The previous code then
offered `effective_source`, which fell back to the machine's suggestion when
nobody had decided. That is not a risk of being bypassed; it is a bypass shipped
as a convenience -- any agent would reasonably write
`synthesise(rec.effective_source)` and the constraint would be gone.

An API must not make violating its own invariant the easy path. An undecided
recommendation therefore has no source at all.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from media_core.timeline import SampleRange


class PerformanceSource(StrEnum):
    HUMAN = "human"
    CLONE = "clone"
    TTS = "tts"


class OrderState(StrEnum):
    NOT_REQUESTED = "not_requested"
    PREPARING = "preparing"
    QUEUED = "queued"
    RECORDED = "recorded"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class DecisionRequired(RuntimeError):
    """A machine recommendation was used as though it had been approved."""


LOW_RISK_ROLES = frozenset({"guide_vocal", "backing", "harmony", "draft"})


@dataclass(frozen=True, slots=True)
class SourceRecommendation:
    span: SampleRange
    proposed_source: PerformanceSource
    reasons: tuple[str, ...]
    estimated_cost: float | None = None
    calibrated_confidence: float | None = None
    decided_by_human: PerformanceSource | None = None

    @property
    def is_decided(self) -> bool:
        return self.decided_by_human is not None

    @property
    def decided_source(self) -> PerformanceSource | None:
        """None until a human decides. There is deliberately no fallback."""
        return self.decided_by_human

    def require_decision(self) -> PerformanceSource:
        """Call before acting. Loud failure beats a silent bypass."""
        if self.decided_by_human is None:
            raise DecisionRequired(
                f"segment at {self.span.start_seconds:.2f}s carries only a "
                f"machine recommendation ({self.proposed_source.value}); a human "
                f"must confirm before it can be performed"
            )
        return self.decided_by_human


@dataclass(slots=True)
class SegmentAssignment:
    span: SampleRange
    source: PerformanceSource
    role: str
    rationale: str | None = None


@dataclass(slots=True)
class PerformanceOrder:
    id: str
    version_id: str
    performer_id: str | None = None
    state: OrderState = OrderState.NOT_REQUESTED
    assignments: list[SegmentAssignment] = field(default_factory=list)
    clone_licence_id: str | None = None

    def requires_clone_licence(self) -> bool:
        return any(a.source is PerformanceSource.CLONE for a in self.assignments)

    def synthetic_ratio(self) -> float:
        if not self.assignments:
            return 0.0
        n = sum(1 for a in self.assignments if a.source is not PerformanceSource.HUMAN)
        return n / len(self.assignments)
