from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from audio_kernel.capabilities import CapabilityCategory, CapabilityRegistry

from .contracts import ActionPlan, AudioOperation, ExecutionRecord, HostGrant, StepOutcome, StepRisk

Approval = Callable[[object], bool]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class CapabilityExecutor:
    def __init__(self, registry: CapabilityRegistry) -> None:
        self.registry = registry

    def execute(
        self,
        operation: AudioOperation,
        plan: ActionPlan,
        *,
        approve: Approval | None = None,
        host_grants: Sequence[HostGrant] | None = None,
        now: datetime | None = None,
    ) -> ExecutionRecord:
        if plan.operation_id != operation.operation_id:
            raise ValueError("plan does not belong to operation")
        # The unauthenticated approve callback (a test double by nature) and
        # structured Host grants must never both be active: a caller that
        # holds real grants must not keep a wildcard callback as fallback.
        if host_grants is not None and approve is not None:
            raise ValueError(
                "approve callback and host_grants are mutually exclusive; pass host_grants only"
            )
        # An injected ``now`` is an explicit deterministic override (tests).
        # Without it each step re-reads the real clock, so a grant that
        # expires while an earlier provider call is still running cannot
        # authorize a later step of the same plan.
        if now is not None and now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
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
            # Resolve the step's source artifact before any approval is
            # consumed: a malformed plan must fail fast instead of burning a
            # real Host grant on a step that can never run.
            source = artifact_map.get(step.source_artifact_id)
            if source is None:
                raise ValueError(f"missing source artifact: {step.source_artifact_id}")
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
            step_now = now if now is not None else _utc_now()
            grant_provenance: dict[str, str] | None = None
            if must_approve:
                if host_grants is not None:
                    # Structured grants are the trusted path. Every rejection
                    # reason is fail-closed and names why the token was not
                    # spent, so a forged or stale grant can never widen scope.
                    matching = [
                        grant
                        for grant in host_grants
                        if grant.operation_id == operation.operation_id
                        and grant.capability_id == step.capability_id
                        and (grant.step_id is None or grant.step_id == step.step_id)
                        and grant.consumed_at is None
                    ]
                    live = [
                        grant
                        for grant in matching
                        if not grant.is_expired(now=step_now)
                        and (grant.issued_at is None or step_now >= grant.issued_at)
                    ]
                    if live:
                        grant = live[0]
                        grant.consume(now=step_now)
                        grant_provenance = grant.provenance()
                    else:
                        if matching:
                            reason = (
                                f"host grant for {step.capability_id} expired or is not yet valid"
                            )
                        elif any(
                            grant.operation_id == operation.operation_id
                            and grant.capability_id == step.capability_id
                            and (grant.step_id is None or grant.step_id == step.step_id)
                            and grant.consumed_at is not None
                            for grant in host_grants
                        ):
                            reason = f"host grant for {step.capability_id} was already consumed"
                        elif any(
                            grant.operation_id == operation.operation_id
                            and grant.consumed_at is None
                            for grant in host_grants
                        ):
                            reason = (
                                f"no host grant covers capability {step.capability_id}"
                                " in this operation"
                            )
                        else:
                            reason = f"no unconsumed host grant covers step {step.step_id}"
                        outcomes.append(
                            StepOutcome(
                                step.step_id,
                                step.capability_id,
                                "approval_required",
                                error=reason,
                            )
                        )
                        return ExecutionRecord(
                            operation.operation_id, plan.plan_id, tuple(outcomes), "blocked"
                        )
                elif not (approve and approve(step)):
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
            try:
                result = self.registry.execute(
                    step.capability_id,
                    source_uri=source.uri,
                    parameters=step.parameters,
                )
            except Exception as exc:
                # The grant was spent on this attempt, so the failure record
                # must still carry its provenance for audit.
                failed_payload: dict[str, object] = {}
                if grant_provenance is not None:
                    failed_payload["host_grant"] = grant_provenance
                outcomes.append(
                    StepOutcome(
                        step.step_id,
                        step.capability_id,
                        "failed",
                        payload=failed_payload,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                )
                return ExecutionRecord(
                    operation.operation_id, plan.plan_id, tuple(outcomes), "failed"
                )
            payload: dict[str, object] = dict(result.payload)
            if grant_provenance is not None:
                payload["host_grant"] = grant_provenance
            outcomes.append(
                StepOutcome(
                    step.step_id,
                    step.capability_id,
                    "succeeded",
                    payload=payload,
                    artifact_uris=result.artifact_uris,
                )
            )
        return ExecutionRecord(operation.operation_id, plan.plan_id, tuple(outcomes), "succeeded")


__all__ = ["CapabilityExecutor"]
