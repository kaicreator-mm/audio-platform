from __future__ import annotations

from .contracts import ActionPlan, AudioOperation, DecisionPacket, ExecutionRecord


def decision_packet(
    operation: AudioOperation,
    plan: ActionPlan,
    execution: ExecutionRecord | None = None,
    *,
    human_decision: str | None = None,
) -> DecisionPacket:
    observations = tuple(sorted(operation.context.measurements))
    risks = tuple(
        f"{step.step_id}:{step.risk.value}" for step in plan.steps if step.risk.value != "low"
    )
    validation = tuple(
        f"validate:{step.capability_id}"
        for step in plan.steps
        if step.capability_id.startswith("audio.")
    )
    selected = tuple(step.capability_id for step in plan.steps)
    if execution and execution.status != "succeeded":
        risks = risks + (f"execution:{execution.status}",)
    return DecisionPacket(
        operation_id=operation.operation_id,
        harness_snapshot_id=operation.harness_snapshot_id,
        observations=observations,
        selected_actions=selected,
        expected_effects=("Produce evidence before irreversible processing",),
        risks=risks,
        validation_plan=validation,
        human_decision=human_decision,
        ai_runtime_operation_id=plan.ai_runtime_operation_id,
    )


__all__ = ["decision_packet"]
