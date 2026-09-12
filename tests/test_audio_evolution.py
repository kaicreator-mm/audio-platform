from __future__ import annotations

from audio_production import (
    HarnessProposal,
    InMemoryKnowledgePort,
    InMemoryReasoningProposalPort,
    KnowledgeBinding,
    ShadowEvaluation,
    shadow_compare,
)


def test_p2_ports_and_shadow_evaluation_are_deterministic() -> None:
    binding = KnowledgeBinding(
        binding_id="kb.1",
        knowledge_ref="cairn.fact.1",
        harness_package_id="mixing",
        evidence_refs=("evidence.1",),
    )
    knowledge = InMemoryKnowledgePort({binding.binding_id: binding})
    assert knowledge.get_binding("kb.1") == binding

    proposal = HarnessProposal(
        proposal_id="proposal.1",
        package_id="mixing",
        base_version_id="harness.v1",
        changes=({"op": "add", "path": "/rules/rule-1", "value": "prefer no-op"},),
        rationale="Avoid unnecessary processing when evidence is insufficient",
        provenance_refs=("evidence.1",),
    )
    reasoning = InMemoryReasoningProposalPort(proposal)
    assert (
        reasoning.propose(package_id="mixing", base_version_id="harness.v1", context={}) == proposal
    )

    result = shadow_compare(
        proposal.proposal_id,
        baseline={"case-a": True, "case-b": True},
        candidate={"case-a": True, "case-b": True},
    )
    assert isinstance(result, ShadowEvaluation)
    assert result.promotion_allowed is True


def test_shadow_gate_rejects_regression() -> None:
    result = shadow_compare(
        "proposal.bad",
        baseline={"case-a": True, "case-b": True},
        candidate={"case-a": True, "case-b": False},
    )
    assert result.promotion_allowed is False
    assert result.regressions == ("case-b",)
