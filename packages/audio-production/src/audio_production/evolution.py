"""Governed evolution contracts (P2).

No Cairn/dx-service HTTP schema is guessed here. These ports model only the
Audio Platform intent and ship deterministic in-memory fakes for tests.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class KnowledgeBinding:
    binding_id: str
    knowledge_ref: str
    harness_package_id: str
    evidence_refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class HarnessProposal:
    proposal_id: str
    package_id: str
    base_version_id: str
    changes: tuple[Mapping[str, object], ...]
    rationale: str
    provenance_refs: tuple[str, ...] = ()


class CairnKnowledgePort(Protocol):
    def get_binding(self, binding_id: str) -> KnowledgeBinding: ...


class ReasoningProposalPort(Protocol):
    def propose(
        self, *, package_id: str, base_version_id: str, context: Mapping[str, object]
    ) -> HarnessProposal: ...


@dataclass
class InMemoryKnowledgePort:
    bindings: dict[str, KnowledgeBinding] = field(default_factory=dict)

    def get_binding(self, binding_id: str) -> KnowledgeBinding:
        return self.bindings[binding_id]


@dataclass
class InMemoryReasoningProposalPort:
    proposal: HarnessProposal

    def propose(
        self, *, package_id: str, base_version_id: str, context: Mapping[str, object]
    ) -> HarnessProposal:
        if (
            package_id != self.proposal.package_id
            or base_version_id != self.proposal.base_version_id
        ):
            raise ValueError("proposal fake called with unexpected package/version")
        return self.proposal


@dataclass(frozen=True, slots=True)
class ShadowEvaluation:
    proposal_id: str
    baseline_passes: int
    candidate_passes: int
    regressions: tuple[str, ...]
    promotion_allowed: bool


def shadow_compare(
    proposal_id: str,
    baseline: Mapping[str, bool],
    candidate: Mapping[str, bool],
) -> ShadowEvaluation:
    keys = sorted(set(baseline) | set(candidate))
    regressions = tuple(
        key for key in keys if baseline.get(key) is True and candidate.get(key) is not True
    )
    return ShadowEvaluation(
        proposal_id=proposal_id,
        baseline_passes=sum(value is True for value in baseline.values()),
        candidate_passes=sum(value is True for value in candidate.values()),
        regressions=regressions,
        promotion_allowed=not regressions,
    )


__all__ = [
    "CairnKnowledgePort",
    "HarnessProposal",
    "InMemoryKnowledgePort",
    "InMemoryReasoningProposalPort",
    "KnowledgeBinding",
    "ReasoningProposalPort",
    "ShadowEvaluation",
    "shadow_compare",
]
