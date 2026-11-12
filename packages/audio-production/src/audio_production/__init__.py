"""Typed execution layer between Domain Harness and audio providers."""

from .benchmark import BenchmarkCase, BenchmarkResult, evaluate_case
from .contracts import (
    ABComparison,
    ActionPlan,
    ActionStep,
    AudioArtifactRef,
    AudioOperation,
    ContextSnapshot,
    DecisionPacket,
    ExecutionRecord,
    HostGrant,
    OperationState,
    StepOutcome,
    StepRisk,
)
from .creative import CreativeAlternative, CreativeDomain, CreativePlan, diversity_score
from .decision import decision_packet
from .evolution import (
    CairnKnowledgePort,
    HarnessProposal,
    InMemoryKnowledgePort,
    InMemoryReasoningProposalPort,
    KnowledgeBinding,
    ReasoningProposalPort,
    ShadowEvaluation,
    shadow_compare,
)
from .executor import CapabilityExecutor
from .planner import AIRuntimePlanner, DeterministicPlanner
from .workflows import WORKFLOWS, WorkflowSpec

__all__ = [
    "ABComparison",
    "AIRuntimePlanner",
    "ActionPlan",
    "ActionStep",
    "AudioArtifactRef",
    "AudioOperation",
    "BenchmarkCase",
    "BenchmarkResult",
    "CairnKnowledgePort",
    "CapabilityExecutor",
    "ContextSnapshot",
    "CreativeAlternative",
    "CreativeDomain",
    "CreativePlan",
    "DecisionPacket",
    "DeterministicPlanner",
    "ExecutionRecord",
    "HostGrant",
    "HarnessProposal",
    "InMemoryKnowledgePort",
    "InMemoryReasoningProposalPort",
    "KnowledgeBinding",
    "OperationState",
    "ReasoningProposalPort",
    "ShadowEvaluation",
    "StepOutcome",
    "StepRisk",
    "WORKFLOWS",
    "WorkflowSpec",
    "decision_packet",
    "diversity_score",
    "evaluate_case",
    "shadow_compare",
]
