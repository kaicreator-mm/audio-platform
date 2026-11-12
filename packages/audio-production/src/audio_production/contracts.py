"""Audio production contracts layered above jobs and provider libraries."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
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


@dataclass(frozen=True, slots=True)
class StepOutcome:
    step_id: str
    capability_id: str
    status: str
    payload: Mapping[str, object] = field(default_factory=dict)
    artifact_uris: tuple[str, ...] = ()
    error: str | None = None

    def __post_init__(self) -> None:
        assert_canonical_data(self.payload, "audio_production.step_outcome.payload")
        object.__setattr__(self, "payload", dict(self.payload))


@dataclass(slots=True)
class HostGrant:
    """Single-use Host approval token for one capability of one operation.

    The platform cannot authenticate the granting principal: ``host_id`` is
    the identity attested by the real Host boundary and verifying that
    attestation remains a Source Owner / Host decision outside this package.
    What the platform enforces deterministically is the token's structure:

    - identity provenance: ``grant_id`` and ``host_id`` are recorded on the
      StepOutcome payload of each step whose execution the grant authorized,
      including provider-failure outcomes;
    - scope: the grant names exactly one ``operation_id`` and
      ``capability_id`` and, when ``step_id`` is set, only that step; when
      ``issued_at`` is set, the grant is invalid before that moment;
    - validity window: ``expires_at`` and ``issued_at`` must be timezone-aware
      datetimes (compared as absolute time; UTC recommended) and a grant
      outside its window authorizes nothing;
    - replay: a grant is consumed on first use and can never authorize a
      second execution.

    This dataclass is deliberately not frozen: consumption is state the
    token itself owns, so a shared grant cannot be double-spent by passing
    it to two executors. That guarantee is in-process only — code holding
    the token can reset ``consumed_at``; durable replay/revocation state
    belongs to the real Host boundary and is out of scope here.
    """

    grant_id: str
    host_id: str
    operation_id: str
    capability_id: str
    expires_at: datetime
    step_id: str | None = None
    issued_at: datetime | None = None
    consumed_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.grant_id or not self.host_id or not self.operation_id:
            raise ValueError("grant_id, host_id and operation_id are required")
        if not self.capability_id:
            raise ValueError("capability_id is required")
        if self.expires_at.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")
        if self.issued_at is not None and self.issued_at.tzinfo is None:
            raise ValueError("issued_at must be timezone-aware")
        if self.issued_at is not None and self.expires_at <= self.issued_at:
            raise ValueError("expires_at must be after issued_at")

    def is_expired(self, *, now: datetime) -> bool:
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        return now >= self.expires_at

    def consume(self, *, now: datetime) -> None:
        """Spend the grant; a second call is a replay and is rejected."""
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        if self.consumed_at is not None:
            raise ValueError(f"host grant {self.grant_id} was already consumed")
        self.consumed_at = now

    def provenance(self) -> dict[str, str]:
        """Canonical payload fragment recording who authorized a step."""
        return {
            "grant_id": self.grant_id,
            "host_id": self.host_id,
            "operation_id": self.operation_id,
            "capability_id": self.capability_id,
            "expires_at": self.expires_at.isoformat(),
            "consumed_at": self.consumed_at.isoformat() if self.consumed_at else "",
        }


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
    "HostGrant",
    "OperationState",
    "StepOutcome",
    "StepRisk",
]
