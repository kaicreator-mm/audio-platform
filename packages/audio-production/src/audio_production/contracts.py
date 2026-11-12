"""Audio production contracts layered above jobs and provider libraries."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from audio_harness.contracts import assert_canonical_data


class OperationState(StrEnum):
    DRAFT = "draft"
    PLANNED = "planned"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepRisk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class AudioArtifactRef:
    artifact_id: str
    uri: str
    role: str = "source"
    content_hash: str | None = None

    def __post_init__(self) -> None:
        if not self.artifact_id or not self.uri or not self.role:
            raise ValueError("artifact_id, uri and role are required")


@dataclass(frozen=True, slots=True)
class ContextSnapshot:
    context_id: str
    facts: Mapping[str, object] = field(default_factory=dict)
    measurements: Mapping[str, object] = field(default_factory=dict)
    human_choices: Mapping[str, object] = field(default_factory=dict)
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.context_id:
            raise ValueError("context_id is required")
        for name, value in (
            ("facts", self.facts),
            ("measurements", self.measurements),
            ("human_choices", self.human_choices),
        ):
            assert_canonical_data(value, f"audio_production.context.{name}")
            object.__setattr__(self, name, dict(value))

    def as_mapping(self) -> dict[str, object]:
        return {
            "context_id": self.context_id,
            "facts": dict(self.facts),
            "measurements": dict(self.measurements),
            "human_choices": dict(self.human_choices),
            "evidence_refs": list(self.evidence_refs),
        }


@dataclass(frozen=True, slots=True)
class AudioOperation:
    operation_id: str
    operation_kind: str
    goal: str
    input_artifacts: tuple[AudioArtifactRef, ...]
    harness_snapshot_id: str
    requested_capabilities: tuple[str, ...]
    context: ContextSnapshot
    state: OperationState = OperationState.DRAFT

    def __post_init__(self) -> None:
        if not self.operation_id or not self.operation_kind or not self.goal:
            raise ValueError("operation_id, operation_kind and goal are required")
        if not self.harness_snapshot_id:
            raise ValueError("harness_snapshot_id is required")
        if not self.input_artifacts:
            raise ValueError("an AudioOperation requires at least one input artifact")
        if len(set(self.requested_capabilities)) != len(self.requested_capabilities):
            raise ValueError("requested_capabilities must not contain duplicates")


@dataclass(frozen=True, slots=True)
class ActionStep:
    step_id: str
    capability_id: str
    source_artifact_id: str
    parameters: Mapping[str, object] = field(default_factory=dict)
    risk: StepRisk = StepRisk.LOW
    requires_approval: bool = False
    output_role: str | None = None

    def __post_init__(self) -> None:
        if not self.step_id or not self.capability_id or not self.source_artifact_id:
            raise ValueError("step_id, capability_id and source_artifact_id are required")
        assert_canonical_data(self.parameters, "audio_production.action_step.parameters")
        object.__setattr__(self, "parameters", dict(self.parameters))


@dataclass(frozen=True, slots=True)
class ActionPlan:
    plan_id: str
    operation_id: str
    steps: tuple[ActionStep, ...]
    planner: str
    ai_runtime_operation_id: str | None = None

    def __post_init__(self) -> None:
        if not self.plan_id or not self.operation_id or not self.planner:
            raise ValueError("plan_id, operation_id and planner are required")
        ids = [step.step_id for step in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError("action step ids must be unique")


class StepOutcomeCode(StrEnum):
    """Typed step outcome; authorization denial is distinct from provider failure."""

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    APPROVAL_REQUIRED = "approval_required"
    DISALLOWED_CAPABILITY = "disallowed_capability"
    CAPABILITY_UNAVAILABLE = "capability_unavailable"
    NO_CAPABILITY_SCOPE = "NO_CAPABILITY_SCOPE"
    HOST_GRANT_REQUIRED = "HOST_GRANT_REQUIRED"
    HOST_GRANT_INVALID = "HOST_GRANT_INVALID"
    HOST_GRANT_PRINCIPAL_MISMATCH = "HOST_GRANT_PRINCIPAL_MISMATCH"
    HOST_GRANT_EXPIRY_TOO_LONG = "HOST_GRANT_EXPIRY_TOO_LONG"
    HOST_GRANT_EXPIRED = "HOST_GRANT_EXPIRED"
    HOST_GRANT_SCOPE_MISMATCH = "HOST_GRANT_SCOPE_MISMATCH"
    HOST_GRANT_SOURCE_UNVERIFIED = "HOST_GRANT_SOURCE_UNVERIFIED"
    HOST_GRANT_SOURCE_MISMATCH = "HOST_GRANT_SOURCE_MISMATCH"
    HOST_GRANT_REVOKED = "HOST_GRANT_REVOKED"
    HOST_GRANT_REPLAYED = "HOST_GRANT_REPLAYED"


@dataclass(frozen=True, slots=True)
class StepOutcome:
    step_id: str
    capability_id: str
    status: StepOutcomeCode
    payload: Mapping[str, object] = field(default_factory=dict)
    artifact_uris: tuple[str, ...] = ()
    error: str | None = None
    # Receipt binds a consumed Host grant; it does not prove Provider output.
    host_receipt_id: str | None = None

    def __post_init__(self) -> None:
        assert_canonical_data(self.payload, "audio_production.step_outcome.payload")
        object.__setattr__(self, "payload", dict(self.payload))


@dataclass(frozen=True, slots=True)
class ExecutionRecord:
    operation_id: str
    plan_id: str
    outcomes: tuple[StepOutcome, ...]
    status: str


@dataclass(frozen=True, slots=True)
class DecisionPacket:
    operation_id: str
    harness_snapshot_id: str
    observations: tuple[str, ...]
    selected_actions: tuple[str, ...]
    alternatives: tuple[Mapping[str, object], ...] = ()
    expected_effects: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()
    validation_plan: tuple[str, ...] = ()
    human_decision: str | None = None
    confidence_label: str | None = None
    ai_runtime_operation_id: str | None = None

    def __post_init__(self) -> None:
        for alternative in self.alternatives:
            assert_canonical_data(alternative, "audio_production.decision_packet.alternative")

    def as_mapping(self) -> dict[str, object]:
        return {
            "operation_id": self.operation_id,
            "harness_snapshot_id": self.harness_snapshot_id,
            "observations": list(self.observations),
            "selected_actions": list(self.selected_actions),
            "alternatives": [dict(item) for item in self.alternatives],
            "expected_effects": list(self.expected_effects),
            "risks": list(self.risks),
            "validation_plan": list(self.validation_plan),
            "human_decision": self.human_decision,
            "confidence_label": self.confidence_label,
            "ai_runtime_operation_id": self.ai_runtime_operation_id,
        }


@dataclass(frozen=True, slots=True)
class ABComparison:
    before_artifact_id: str
    after_artifact_id: str
    measurement_delta: Mapping[str, object] = field(default_factory=dict)
    preference: str | None = None

    def __post_init__(self) -> None:
        assert_canonical_data(self.measurement_delta, "audio_production.ab.measurement_delta")
        object.__setattr__(self, "measurement_delta", dict(self.measurement_delta))


__all__ = [
    "ABComparison",
    "ActionPlan",
    "ActionStep",
    "AudioArtifactRef",
    "AudioOperation",
    "ContextSnapshot",
    "DecisionPacket",
    "ExecutionRecord",
    "OperationState",
    "StepOutcome",
    "StepOutcomeCode",
    "StepRisk",
]
