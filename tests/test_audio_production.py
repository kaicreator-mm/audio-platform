from __future__ import annotations

import math
import struct
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from adapters.ai_runtime import FakeAIExecution
from audio_kernel.capabilities import (
    AudioCapability,
    Availability,
    CapabilityCategory,
    CapabilityRegistry,
)
from audio_production import (
    ActionPlan,
    ActionStep,
    AIRuntimePlanner,
    AudioArtifactRef,
    AudioOperation,
    CapabilityExecutor,
    ContextSnapshot,
    DeterministicPlanner,
    HostGrant,
    StepRisk,
    decision_packet,
)
from audio_providers import default_registry


def _tone(path: Path, *, rate: int = 48000, seconds: float = 0.5) -> Path:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        for index in range(int(rate * seconds)):
            value = int(5000 * math.sin(2 * math.pi * 440 * index / rate))
            handle.writeframesraw(struct.pack("<h", value))
    return path


def _operation(path: Path, capabilities: tuple[str, ...]) -> AudioOperation:
    return AudioOperation(
        operation_id="op.test.1",
        operation_kind="source_inspection",
        goal="Inspect source before processing",
        input_artifacts=(AudioArtifactRef("source", str(path)),),
        harness_snapshot_id="harness.snapshot.test",
        requested_capabilities=capabilities,
        context=ContextSnapshot("ctx.test", facts={"delivery": "internal"}),
    )


def test_deterministic_planner_only_emits_registered_allowed_capabilities(tmp_path: Path) -> None:
    registry = default_registry()
    source = _tone(tmp_path / "tone.wav")
    allowed = tuple(
        capability_id
        for capability_id in ("media.probe", "audio.loudness.ebur128", "audio.analysis.spectral")
        if registry.describe(capability_id).availability == Availability.AVAILABLE
    )
    if not allowed:
        # SC05 policy: an empty requested scope cannot be planned at all, so
        # the test premise needs at least one available inspection capability
        # (runner images without ffmpeg have none).
        pytest.skip("no baseline inspection capabilities available")
    operation = _operation(source, allowed)
    plan = DeterministicPlanner().plan(operation, registry)
    assert all(step.capability_id in allowed for step in plan.steps)
    assert all(step.risk == StepRisk.LOW for step in plan.steps)


def test_deterministic_operation_executes_and_builds_decision_packet(tmp_path: Path) -> None:
    registry = default_registry()
    source = _tone(tmp_path / "tone.wav")
    allowed = tuple(
        capability_id
        for capability_id in ("media.probe", "audio.loudness.ebur128", "audio.analysis.spectral")
        if registry.describe(capability_id).availability == Availability.AVAILABLE
    )
    if not allowed:
        pytest.skip("no baseline inspection capabilities available")
    operation = _operation(source, allowed)
    plan = DeterministicPlanner().plan(operation, registry)
    record = CapabilityExecutor(registry).execute(operation, plan)
    assert record.status == "succeeded"
    packet = decision_packet(operation, plan, record)
    assert packet.operation_id == operation.operation_id
    assert packet.harness_snapshot_id == operation.harness_snapshot_id
    assert packet.selected_actions == tuple(step.capability_id for step in plan.steps)
    assert packet.validation_plan


def test_ai_runtime_planner_rejects_invented_capability(tmp_path: Path) -> None:
    source = _tone(tmp_path / "tone.wav")
    operation = _operation(source, ("media.probe",))
    fake = FakeAIExecution(
        responses={
            "audio.production.plan": {"steps": [{"capability_id": "audio.magic.nonexistent"}]}
        }
    )
    with pytest.raises(KeyError, match="audio.magic.nonexistent"):
        AIRuntimePlanner(fake).plan(operation, default_registry())


def test_ai_runtime_planner_accepts_typed_registered_action(tmp_path: Path) -> None:
    source = _tone(tmp_path / "tone.wav")
    operation = _operation(source, ("media.probe",))
    fake = FakeAIExecution(
        responses={
            "audio.production.plan": {
                "steps": [
                    {
                        "step_id": "inspect",
                        "capability_id": "media.probe",
                        "source_artifact_id": "source",
                        "parameters": {},
                    }
                ]
            }
        }
    )
    plan = AIRuntimePlanner(fake).plan(operation, default_registry())
    assert plan.ai_runtime_operation_id == "fake:op.test.1"
    assert plan.steps[0].capability_id == "media.probe"


def test_ai_runtime_high_risk_cannot_downgrade_explicit_approval(tmp_path: Path) -> None:
    source = _tone(tmp_path / "high-risk.wav")
    operation = _operation(source, ("media.probe",))
    fake = FakeAIExecution(
        responses={
            "audio.production.plan": {
                "steps": [
                    {
                        "capability_id": "media.probe",
                        "source_artifact_id": "source",
                        "risk": "high",
                        "requires_approval": False,
                    }
                ]
            }
        }
    )
    registry = default_registry()
    plan = AIRuntimePlanner(fake).plan(operation, registry)
    assert plan.steps[0].risk == StepRisk.HIGH
    assert plan.steps[0].requires_approval is True
    record = CapabilityExecutor(registry).execute(operation, plan)
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"


def test_ai_runtime_rejects_non_boolean_approval_flag(tmp_path: Path) -> None:
    source = _tone(tmp_path / "flag.wav")
    operation = _operation(source, ("media.probe",))
    fake = FakeAIExecution(
        responses={
            "audio.production.plan": {
                "steps": [
                    {
                        "capability_id": "media.probe",
                        "source_artifact_id": "source",
                        "risk": "high",
                        "requires_approval": "false",
                    }
                ]
            }
        }
    )
    with pytest.raises(ValueError, match="requires_approval must be a boolean"):
        AIRuntimePlanner(fake).plan(operation, default_registry())


def test_executor_rechecks_high_risk_even_for_forged_unapproved_step(tmp_path: Path) -> None:
    source = _tone(tmp_path / "forged.wav")
    operation = _operation(source, ("media.probe",))
    step = ActionStep(
        step_id="unsafe",
        capability_id="media.probe",
        source_artifact_id="source",
        risk=StepRisk.HIGH,
        requires_approval=False,
    )
    plan = ActionPlan(
        plan_id="plan.forged",
        operation_id=operation.operation_id,
        planner="untrusted",
        steps=(step,),
    )
    record = CapabilityExecutor(default_registry()).execute(operation, plan)
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"


def test_executor_registry_destructive_capability_requires_host_approval(tmp_path: Path) -> None:
    class DestructiveProvider:
        def capabilities(self):
            return (
                AudioCapability(
                    capability_id="test.destructive",
                    category=CapabilityCategory.TRANSFORM,
                    provider="test-only",
                    destructive=True,
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            raise AssertionError("destructive provider must not be invoked without approval")

    registry = CapabilityRegistry()
    registry.register(DestructiveProvider())
    operation = _operation(_tone(tmp_path / "destructive.wav"), ("test.destructive",))
    step = ActionStep(
        step_id="destructive",
        capability_id="test.destructive",
        source_artifact_id="source",
        risk=StepRisk.LOW,
        requires_approval=False,
    )
    plan = ActionPlan(
        plan_id="plan.destructive",
        operation_id=operation.operation_id,
        steps=(step,),
        planner="untrusted",
    )
    record = CapabilityExecutor(registry).execute(operation, plan)
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"


def test_executor_transform_requires_host_approval_even_when_not_destructive(
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    class NonDestructiveTransformProvider:
        def capabilities(self):
            return (
                AudioCapability(
                    capability_id="test.transform.copy",
                    category=CapabilityCategory.TRANSFORM,
                    provider="test-only",
                    destructive=False,
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            calls.append(capability_id)
            from audio_kernel.capabilities import CapabilityResult

            return CapabilityResult(capability_id, payload={"status": "ok"})

    registry = CapabilityRegistry()
    registry.register(NonDestructiveTransformProvider())
    operation = _operation(_tone(tmp_path / "transform.wav"), ("test.transform.copy",))
    # A forged LOW/false plan must not execute a transforming provider without
    # Host approval even when the registry's destructive flag is false.
    plan = ActionPlan(
        plan_id="plan.unapproved-transform",
        operation_id=operation.operation_id,
        planner="untrusted",
        steps=(
            ActionStep(
                step_id="transform",
                capability_id="test.transform.copy",
                source_artifact_id="source",
                risk=StepRisk.LOW,
                requires_approval=False,
            ),
        ),
    )
    blocked = CapabilityExecutor(registry).execute(operation, plan)
    assert blocked.status == "blocked"
    assert blocked.outcomes[0].status == "approval_required"
    assert calls == []

    # The supplied callback is a test double, not proof of real Host identity.
    approved = CapabilityExecutor(registry).execute(operation, plan, approve=lambda _: True)
    assert approved.status == "succeeded"
    assert [outcome.status for outcome in approved.outcomes] == ["succeeded"]
    assert calls == ["test.transform.copy"]


def test_executor_rejects_registered_but_unrequested_capability_without_host_effect(
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    class RegisteredProvider:
        def capabilities(self):
            return (
                AudioCapability(
                    capability_id="test.unrequested",
                    category=CapabilityCategory.PROBE,
                    provider="test-only",
                    destructive=False,
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            calls.append(capability_id)
            raise AssertionError("provider should never run for an unrequested capability")

    registry = CapabilityRegistry()
    registry.register(RegisteredProvider())
    source = _tone(tmp_path / "unrequested.wav")
    operation = _operation(source, ("test.authorized",))
    # Forged or misrouted plan bypasses the AIRuntimePlanner allow-list check.
    plan = ActionPlan(
        plan_id="plan.unrequested",
        operation_id=operation.operation_id,
        planner="external-untrusted",
        steps=(
            ActionStep(
                step_id="step-unrequested",
                capability_id="test.unrequested",
                source_artifact_id="source",
                risk=StepRisk.LOW,
                requires_approval=False,
            ),
        ),
    )
    record = CapabilityExecutor(registry).execute(operation, plan)
    assert record.status == "blocked"
    assert record.outcomes[0].status == "disallowed_capability"
    assert calls == []


def test_executor_stops_after_first_unrequested_capability(
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    class RegisteredProvider:
        def capabilities(self):
            return (
                AudioCapability(
                    capability_id="test.allowed",
                    category=CapabilityCategory.PROBE,
                    provider="test-only",
                ),
                AudioCapability(
                    capability_id="test.unrequested",
                    category=CapabilityCategory.PROBE,
                    provider="test-only",
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            calls.append(capability_id)
            from audio_kernel.capabilities import CapabilityResult

            return CapabilityResult(capability_id, payload={"status": "ok"})

    registry = CapabilityRegistry()
    registry.register(RegisteredProvider())
    operation = _operation(_tone(tmp_path / "two-steps.wav"), ("test.allowed",))
    plan = ActionPlan(
        plan_id="plan.two-step",
        operation_id=operation.operation_id,
        planner="untrusted",
        steps=(
            ActionStep(
                step_id="allowed",
                capability_id="test.allowed",
                source_artifact_id="source",
            ),
            ActionStep(
                step_id="unrequested",
                capability_id="test.unrequested",
                source_artifact_id="source",
            ),
        ),
    )
    record = CapabilityExecutor(registry).execute(operation, plan)
    assert record.status == "blocked"
    assert [outcome.status for outcome in record.outcomes] == [
        "succeeded",
        "disallowed_capability",
    ]
    assert calls == ["test.allowed"]


def test_empty_capability_request_remains_draft_and_cannot_plan(tmp_path: Path) -> None:
    source = _tone(tmp_path / "empty-scope-plan.wav")
    operation = _operation(source, ())
    assert operation.state == "draft"
    registry = default_registry()
    with pytest.raises(ValueError, match="requested_capabilities must be nonempty"):
        DeterministicPlanner().plan(operation, registry)

    class UnexpectedAIRuntime:
        def execute(self, request):
            raise AssertionError("draft-only empty capability request must not invoke AI Runtime")

    with pytest.raises(ValueError, match="requested_capabilities must be nonempty"):
        AIRuntimePlanner(UnexpectedAIRuntime()).plan(operation, registry)


def test_empty_capability_draft_direct_plan_never_invokes_provider_or_approval(
    tmp_path: Path,
) -> None:
    provider_calls: list[str] = []
    approval_calls: list[str] = []

    class ProbeProvider:
        def capabilities(self):
            return (
                AudioCapability(
                    capability_id="test.draft.probe",
                    category=CapabilityCategory.PROBE,
                    provider="test-only",
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            provider_calls.append(capability_id)
            raise AssertionError("draft-only operation must not reach provider")

    registry = CapabilityRegistry()
    registry.register(ProbeProvider())
    operation = _operation(_tone(tmp_path / "empty-scope-executor.wav"), ())
    plan = ActionPlan(
        plan_id="plan.empty-scope",
        operation_id=operation.operation_id,
        planner="untrusted",
        steps=(
            ActionStep(
                step_id="unrequested",
                capability_id="test.draft.probe",
                source_artifact_id="source",
            ),
        ),
    )

    def grant(step):
        approval_calls.append(step.step_id)
        return True

    record = CapabilityExecutor(registry).execute(operation, plan, approve=grant)
    assert record.status == "blocked"
    assert len(record.outcomes) == 1
    assert record.outcomes[0].status == "disallowed_capability"
    assert "draft-only" in (record.outcomes[0].error or "")
    assert provider_calls == []
    assert approval_calls == []


def test_empty_capability_draft_empty_plan_cannot_succeed(tmp_path: Path) -> None:
    operation = _operation(_tone(tmp_path / "empty-steps.wav"), ())
    plan = ActionPlan(
        plan_id="plan.empty-steps",
        operation_id=operation.operation_id,
        planner="untrusted",
        steps=(),
    )
    record = CapabilityExecutor(default_registry()).execute(operation, plan)
    assert record.status == "blocked"
    assert record.outcomes == ()


def _transform_registry(calls: list[str]) -> CapabilityRegistry:
    class TransformProvider:
        def capabilities(self):
            return (
                AudioCapability(
                    capability_id="test.transform.copy",
                    category=CapabilityCategory.TRANSFORM,
                    provider="test-only",
                    destructive=False,
                ),
            )

        def execute(self, capability_id, *, source_uri=None, parameters=None):
            calls.append(capability_id)
            from audio_kernel.capabilities import CapabilityResult

            return CapabilityResult(capability_id, payload={"status": "ok"})

    registry = CapabilityRegistry()
    registry.register(TransformProvider())
    return registry


def _transform_plan(operation: AudioOperation, *, plan_id: str = "plan.host-grant") -> ActionPlan:
    return ActionPlan(
        plan_id=plan_id,
        operation_id=operation.operation_id,
        planner="untrusted",
        steps=(
            ActionStep(
                step_id="transform",
                capability_id="test.transform.copy",
                source_artifact_id="source",
                risk=StepRisk.LOW,
                requires_approval=False,
            ),
        ),
    )


def _grant(**overrides: Any) -> HostGrant:
    now = datetime.now(UTC)
    values: dict[str, Any] = {
        "grant_id": "grant.001",
        "host_id": "host.owner",
        "operation_id": "op.test.1",
        "capability_id": "test.transform.copy",
        "issued_at": now - timedelta(seconds=1),
        "expires_at": now + timedelta(minutes=5),
    }
    values.update(overrides)
    return HostGrant(**values)


def test_host_grant_authorizes_transform_and_records_identity_provenance(
    tmp_path: Path,
) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "granted.wav"), ("test.transform.copy",))
    now = datetime.now(UTC)
    grant = _grant(
        operation_id=operation.operation_id, issued_at=now, expires_at=now + timedelta(minutes=5)
    )
    record = CapabilityExecutor(registry).execute(
        operation,
        _transform_plan(operation),
        host_grants=(grant,),
        now=now,
    )
    assert record.status == "succeeded"
    assert calls == ["test.transform.copy"]
    provenance = record.outcomes[0].payload["host_grant"]
    assert provenance["grant_id"] == "grant.001"
    assert provenance["host_id"] == "host.owner"
    assert provenance["operation_id"] == operation.operation_id
    assert provenance["consumed_at"] != ""
    assert grant.consumed_at is not None


def test_host_grant_for_other_capability_cannot_authorize(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "scope.wav"), ("test.transform.copy",))
    record = CapabilityExecutor(registry).execute(
        operation,
        _transform_plan(operation),
        host_grants=(_grant(capability_id="test.other.capability"),),
    )
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"
    assert "no host grant covers capability test.transform.copy" in (record.outcomes[0].error or "")
    assert calls == []


def test_host_grant_for_other_operation_cannot_authorize(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "operation-scope.wav"), ("test.transform.copy",))
    record = CapabilityExecutor(registry).execute(
        operation,
        _transform_plan(operation),
        host_grants=(_grant(operation_id="op.other.1"),),
    )
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"
    assert "no unconsumed host grant" in (record.outcomes[0].error or "")
    assert calls == []


def test_host_grant_bound_to_other_step_cannot_authorize(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "step-scope.wav"), ("test.transform.copy",))
    record = CapabilityExecutor(registry).execute(
        operation,
        _transform_plan(operation),
        host_grants=(_grant(step_id="step.other"),),
    )
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"
    assert calls == []


def test_expired_host_grant_is_fail_closed(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "expired.wav"), ("test.transform.copy",))
    now = datetime.now(UTC)
    grant = _grant(issued_at=now - timedelta(minutes=2), expires_at=now - timedelta(seconds=1))
    record = CapabilityExecutor(registry).execute(
        operation,
        _transform_plan(operation),
        host_grants=(grant,),
        now=now,
    )
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"
    assert "expired" in (record.outcomes[0].error or "")
    assert calls == []


def test_future_issued_host_grant_is_not_yet_valid(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "not-yet-valid.wav"), ("test.transform.copy",))
    now = datetime.now(UTC)
    grant = _grant(issued_at=now + timedelta(minutes=1), expires_at=now + timedelta(minutes=5))
    record = CapabilityExecutor(registry).execute(
        operation,
        _transform_plan(operation),
        host_grants=(grant,),
        now=now,
    )
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"
    assert "not yet valid" in (record.outcomes[0].error or "")
    assert calls == []
    assert grant.consumed_at is None


def test_empty_host_grants_sequence_is_fail_closed(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "no-grants.wav"), ("test.transform.copy",))
    record = CapabilityExecutor(registry).execute(
        operation,
        _transform_plan(operation),
        host_grants=(),
    )
    assert record.status == "blocked"
    assert record.outcomes[0].status == "approval_required"
    assert calls == []


def test_host_grant_cannot_be_replayed_across_steps_or_executions(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "replay.wav"), ("test.transform.copy",))
    first = ActionPlan(
        plan_id="plan.replay.first",
        operation_id=operation.operation_id,
        planner="untrusted",
        steps=(
            ActionStep(
                step_id="transform-a",
                capability_id="test.transform.copy",
                source_artifact_id="source",
            ),
            ActionStep(
                step_id="transform-b",
                capability_id="test.transform.copy",
                source_artifact_id="source",
            ),
        ),
    )
    grant = _grant()
    record = CapabilityExecutor(registry).execute(operation, first, host_grants=(grant,))
    assert record.status == "blocked"
    assert [outcome.status for outcome in record.outcomes] == ["succeeded", "approval_required"]
    assert "already consumed" in (record.outcomes[1].error or "")
    assert calls == ["test.transform.copy"]
    second = CapabilityExecutor(registry).execute(
        operation, _transform_plan(operation), host_grants=(grant,)
    )
    assert second.status == "blocked"
    assert second.outcomes[0].status == "approval_required"
    assert calls == ["test.transform.copy"]


def test_naive_host_grant_expiry_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        HostGrant(
            grant_id="grant.naive",
            host_id="host.owner",
            operation_id="op.test.1",
            capability_id="test.transform.copy",
            expires_at=datetime(2026, 1, 1),
        )


def test_host_grants_and_approve_callback_are_mutually_exclusive(tmp_path: Path) -> None:
    calls: list[str] = []
    registry = _transform_registry(calls)
    operation = _operation(_tone(tmp_path / "exclusive.wav"), ("test.transform.copy",))
    with pytest.raises(ValueError, match="mutually exclusive"):
        CapabilityExecutor(registry).execute(
            operation,
            _transform_plan(operation),
            approve=lambda step: True,
            host_grants=(_grant(),),
        )
    assert calls == []
