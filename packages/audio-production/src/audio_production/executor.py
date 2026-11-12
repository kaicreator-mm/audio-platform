from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from audio_kernel.capabilities import Availability, CapabilityCategory, CapabilityRegistry

from .contracts import (
    ActionPlan,
    AudioOperation,
    ExecutionRecord,
    StepOutcome,
    StepOutcomeCode,
    StepRisk,
)
from .host_grants import SignedHostGrant, SqliteHostGrantAdapter

Approval = Callable[[object], bool]


class CapabilityExecutor:
    def __init__(
        self,
        registry: CapabilityRegistry,
        *,
        host_authorization: SqliteHostGrantAdapter | None = None,
    ) -> None:
        # Reject arbitrary duck-typed authorizers: returning allowed=True is
        # not proof of a Host signature or a durable one-use receipt.
        if (
            host_authorization is not None
            and type(host_authorization) is not SqliteHostGrantAdapter  # noqa: E721
        ):
            raise TypeError("trusted Host grant adapter required")
        self.registry = registry
        self.host_authorization = host_authorization

    def execute(
        self,
        operation: AudioOperation,
        plan: ActionPlan,
        *,
        approve: Approval | None = None,
        grants: Mapping[str, SignedHostGrant] | None = None,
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
                        StepOutcomeCode.NO_CAPABILITY_SCOPE,
                        error="empty requested_capabilities is draft-only",
                    )
                    for step in plan.steps
                ),
                "blocked",
            )
        # A nonempty requested list cannot turn an empty plan into an effect success.
        if not plan.steps:
            return ExecutionRecord(operation.operation_id, plan.plan_id, (), "blocked")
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
                        StepOutcomeCode.DISALLOWED_CAPABILITY,
                        error="capability was not requested for this operation",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            capability = self.registry.describe(step.capability_id)
            if capability.availability != Availability.AVAILABLE:
                outcomes.append(
                    StepOutcome(
                        step.step_id, step.capability_id, StepOutcomeCode.CAPABILITY_UNAVAILABLE
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            source = artifact_map.get(step.source_artifact_id)
            if source is None:
                raise ValueError(f"missing source artifact: {step.source_artifact_id}")
            # Registry availability is NOT an authorization. Every step,
            # including LOW/PROBE, requires a Host-issued bound one-use grant.
            # HIGH/destructive/TRANSFORM additionally requires Host-authenticated
            # human consent, even for an AI-forged LOW/false ActionStep.
            must_approve = (
                step.requires_approval
                or step.risk == StepRisk.HIGH
                or capability.destructive
                or capability.category == CapabilityCategory.TRANSFORM
            )
            grant = grants.get(step.step_id) if grants is not None else None
            if self.host_authorization is None or grant is None:
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        (
                            StepOutcomeCode.APPROVAL_REQUIRED
                            if must_approve
                            else StepOutcomeCode.HOST_GRANT_REQUIRED
                        ),
                        error="trusted Host grant is required before provider dispatch",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            # A caller callback can veto a Host-approved action, but a True
            # return cannot mint or substitute for the Host's signed grant.
            if must_approve and approve is not None and not approve(step):
                outcomes.append(
                    StepOutcome(step.step_id, step.capability_id, StepOutcomeCode.APPROVAL_REQUIRED)
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            decision = self.host_authorization.authorize_and_consume(
                grant,
                operation,
                plan,
                step,
                source,
                human_approval_required=must_approve,
            )
            if not decision.allowed:
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        StepOutcomeCode(decision.code)
                        if decision.code in StepOutcomeCode._value2member_map_
                        else StepOutcomeCode.HOST_GRANT_INVALID,
                        error="trusted Host denied the effect",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            # Fail closed without a Host-verified byte snapshot: dispatching the
            # caller's mutable path would allow unverified bytes to be effected
            # under an approved grant (TOCTOU). The executor never falls back
            # to source.uri, and a trusted adapter always carries the binding.
            effect_uri = decision.effect_source_uri
            if not effect_uri:
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        StepOutcomeCode.HOST_GRANT_INVALID,
                        error="Host decision carried no verified-byte source binding",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                )
            try:
                result = self.registry.execute(
                    step.capability_id,
                    source_uri=effect_uri,
                    parameters=step.parameters,
                )
            except Exception as exc:
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        StepOutcomeCode.FAILED,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), StepOutcomeCode.FAILED
                )
            finally:
                # The snapshot exists only for the duration of the effect.
                try:
                    Path(effect_uri).unlink(missing_ok=True)
                except OSError:
                    pass
            outcomes.append(
                StepOutcome(
                    step.step_id,
                    step.capability_id,
                    StepOutcomeCode.SUCCEEDED,
                    payload=result.payload,
                    artifact_uris=result.artifact_uris,
                    host_receipt_id=decision.receipt_id,
                )
            )
        return ExecutionRecord(
            operation.operation_id, plan.plan_id, tuple(outcomes), StepOutcomeCode.SUCCEEDED
        )


__all__ = ["CapabilityExecutor"]
