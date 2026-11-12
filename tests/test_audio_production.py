from __future__ import annotations

import hashlib
import math
import struct
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path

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
    StepRisk,
    decision_packet,
)
from audio_production.host_grants import HostGrantIssuer, SqliteHostGrantAdapter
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
        input_artifacts=(
            AudioArtifactRef(
                "source",
                str(path),
                content_hash="sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(),
            ),
        ),
        harness_snapshot_id="harness.snapshot.test",
        requested_capabilities=capabilities,
        context=ContextSnapshot("ctx.test", facts={"delivery": "internal"}),
    )


def _host_grants(
    tmp_path: Path,
    operation: AudioOperation,
    plan: ActionPlan,
    *,
    approved_steps: tuple[str, ...] = (),
):
    """Real SQLite-backed, single-use, Host-signed local-file grant fixture.

    The test issuer represents a trusted Host; this is not an OS principal proof.
    """
    key = b"audio-sc05-test-host-key-32bytes-minimum"
    issuer = HostGrantIssuer(key)
    adapter = SqliteHostGrantAdapter(key, tmp_path / "host-grant-ledger.db", "test-user")
    source_by_id = {source.artifact_id: source for source in operation.input_artifacts}
    grants = {
        step.step_id: issuer.issue(
            operation,
            plan,
            step,
            source_by_id[step.source_artifact_id],
            verified_principal_id="test-user",
            expires_at=(datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
            human_approved=step.step_id in approved_steps,
        )
        for step in plan.steps
        if step.capability_id in operation.requested_capabilities
    }
    return adapter, grants


def test_deterministic_planner_only_emits_registered_allowed_capabilities(tmp_path: Path) -> None:
    registry = default_registry()
    source = _tone(tmp_path / "tone.wav")
    allowed = tuple(
        capability_id
        for capability_id in ("media.probe", "audio.loudness.ebur128", "audio.analysis.spectral")
        if registry.describe(capability_id).availability == Availability.AVAILABLE
    )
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
    host, grants = _host_grants(tmp_path, operation, plan)
    record = CapabilityExecutor(registry, host_authorization=host).execute(
        operation, plan, grants=grants
    )
    assert record.status == "succeeded"
    assert all(outcome.host_receipt_id for outcome in record.outcomes)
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

    # A boolean callback alone remains unauthorized. Only a signed Host grant
    # with an independently recorded human approval may permit a transform.
    callback_only = CapabilityExecutor(registry).execute(operation, plan, approve=lambda _: True)
    assert callback_only.status == "blocked"
    assert calls == []
    host, grants = _host_grants(tmp_path, operation, plan, approved_steps=("transform",))
    approved = CapabilityExecutor(registry, host_authorization=host).execute(
        operation, plan, approve=lambda _: True, grants=grants
    )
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
    host, grants = _host_grants(tmp_path, operation, plan)
    record = CapabilityExecutor(registry, host_authorization=host).execute(
        operation, plan, grants=grants
    )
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
    assert record.outcomes[0].status == "NO_CAPABILITY_SCOPE"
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
