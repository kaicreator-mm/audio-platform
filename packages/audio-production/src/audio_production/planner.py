from __future__ import annotations

from collections.abc import Mapping

from audio_harness.ai_runtime import AIExecutionPort, HarnessOperationRequest
from audio_kernel.capabilities import CapabilityRegistry

from .contracts import ActionPlan, ActionStep, AudioOperation, StepRisk
from .workflows import deterministic_steps


class DeterministicPlanner:
    def plan(self, operation: AudioOperation, registry: CapabilityRegistry) -> ActionPlan:
        # Owner SC05: empty scope is a no-effect draft, never an execution grant.
        if not operation.requested_capabilities:
            raise ValueError("requested_capabilities must be nonempty to plan")
        steps = deterministic_steps(operation)
        for step in steps:
            registry.describe(step.capability_id)
        return ActionPlan(
            plan_id=f"plan.{operation.operation_id}.deterministic",
            operation_id=operation.operation_id,
            steps=steps,
            planner="deterministic-workflow",
        )


class AIRuntimePlanner:
    """Use AI Runtime only for structured action selection.

    Provider/model routing remains outside Audio Platform. Returned steps are
    validated against the capability registry, so a model cannot invent tools.
    """

    def __init__(self, port: AIExecutionPort) -> None:
        self.port = port

    def plan(self, operation: AudioOperation, registry: CapabilityRegistry) -> ActionPlan:
        # Owner SC05: empty scope is a no-effect draft, never an execution grant.
        if not operation.requested_capabilities:
            raise ValueError("requested_capabilities must be nonempty to plan")
        request = HarnessOperationRequest(
            operation_id=operation.operation_id,
            trace_id=operation.operation_id,
            intent="audio.production.plan",
            goal=operation.goal,
            harness_snapshot_id=operation.harness_snapshot_id,
            allowed_capabilities=operation.requested_capabilities,
            evidence_refs=operation.context.evidence_refs,
            context=operation.context.as_mapping(),
            output_schema={"type": "object", "required": ["steps"]},
        )
        result = self.port.execute(request)
        raw_steps = result.payload.get("steps")
        if not isinstance(raw_steps, list):
            raise ValueError("AI Runtime plan payload.steps must be a list")
        input_ids = {item.artifact_id for item in operation.input_artifacts}
        steps: list[ActionStep] = []
        for index, raw in enumerate(raw_steps, start=1):
            if not isinstance(raw, Mapping):
                raise ValueError("AI Runtime plan steps must be mappings")
            capability_id = raw.get("capability_id")
            if not isinstance(capability_id, str):
                raise ValueError("capability_id is required")
            registry.describe(capability_id)
            if (
                operation.requested_capabilities
                and capability_id not in operation.requested_capabilities
            ):
                raise ValueError(f"AI Runtime selected disallowed capability: {capability_id}")
            source_id = raw.get("source_artifact_id", operation.input_artifacts[0].artifact_id)
            if source_id not in input_ids:
                raise ValueError(f"unknown source artifact: {source_id}")
            parameters = raw.get("parameters", {})
            if not isinstance(parameters, Mapping):
                raise ValueError("step parameters must be a mapping")
            risk = StepRisk(str(raw.get("risk", "low")))
            approval_flag = raw.get("requires_approval", False)
            if not isinstance(approval_flag, bool):
                raise ValueError("requires_approval must be a boolean")
            # Model output can request *more* caution, never turn off HIGH-risk approval.
            requires_approval = approval_flag or risk == StepRisk.HIGH
            steps.append(
                ActionStep(
                    step_id=str(raw.get("step_id") or f"step-{index:02d}"),
                    capability_id=capability_id,
                    source_artifact_id=str(source_id),
                    parameters=dict(parameters),
                    risk=risk,
                    requires_approval=requires_approval,
                    output_role=(str(raw["output_role"]) if raw.get("output_role") else None),
                )
            )
        return ActionPlan(
            plan_id=f"plan.{operation.operation_id}.ai",
            operation_id=operation.operation_id,
            steps=tuple(steps),
            planner="ai-runtime",
            ai_runtime_operation_id=result.ai_runtime_operation_id,
        )


__all__ = ["AIRuntimePlanner", "DeterministicPlanner"]
