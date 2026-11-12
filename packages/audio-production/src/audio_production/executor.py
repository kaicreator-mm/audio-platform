from __future__ import annotations

from collections.abc import Callable

from audio_kernel.capabilities import CapabilityCategory, CapabilityRegistry

from .contracts import ActionPlan, AudioOperation, ExecutionRecord, StepOutcome, StepRisk

Approval = Callable[[object], bool]


class CapabilityExecutor:
    def __init__(self, registry: CapabilityRegistry) -> None:
        self.registry = registry

    def execute(
        self,
        operation: AudioOperation,
        plan: ActionPlan,
        *,
        approve: Approval | None = None,
    ) -> ExecutionRecord:
        if plan.operation_id != operation.operation_id:
            raise ValueError("plan does not belong to operation")
        # SC05 Owner policy: an empty capability tuple is a draft/no-effect
        # request, not permission to execute any registered capability.
        if not operation.requested_capabilities:
            return ExecutionRecord(
                operation.operation_id,
                plan.plan_id,
                tuple(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        "disallowed_capability",
                        error="empty requested_capabilities is draft-only",
                    )
                    for step in plan.steps
                ),
                "blocked",
            )
        artifact_map = {item.artifact_id: item for item in operation.input_artifacts}
        outcomes: list[StepOutcome] = []
        for step in plan.steps:
            # Direct/forged plans must respect the nonempty request allow-list,
            # even when the planner was bypassed.
            if step.capability_id not in operation.requested_capabilities:
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        "disallowed_capability",
                        error="capability was not requested for this operation",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            capability = self.registry.describe(step.capability_id)
            # A planner-authored LOW risk / false flag cannot override the
            # workflow's human-approval default for audio transforms. Transform
            # providers commonly preserve the original file and therefore set
            # destructive=False; that flag alone is not an approval policy.
            must_approve = (
                step.requires_approval
                or step.risk == StepRisk.HIGH
                or capability.destructive
                or capability.category == CapabilityCategory.TRANSFORM
            )
            if must_approve and not (approve and approve(step)):
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        "approval_required",
                        error="human approval is required",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            source = artifact_map.get(step.source_artifact_id)
            if source is None:
                raise ValueError(f"missing source artifact: {step.source_artifact_id}")
            try:
                result = self.registry.execute(
                    step.capability_id,
                    source_uri=source.uri,
                    parameters=step.parameters,
                )
            except Exception as exc:
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        "failed",
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "failed"
                )
            outcomes.append(
                StepOutcome(
                    step.step_id,
                    step.capability_id,
                    "succeeded",
                    payload=result.payload,
                    artifact_uris=result.artifact_uris,
                )
            )
        return ExecutionRecord(operation.operation_id, plan.plan_id, tuple(outcomes), "succeeded")


__all__ = ["CapabilityExecutor"]
