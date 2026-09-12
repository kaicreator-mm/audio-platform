from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

import pytest
from adapters.ai_runtime import FakeAIExecution
from audio_kernel.capabilities import Availability
from audio_production import (
    AIRuntimePlanner,
    AudioArtifactRef,
    AudioOperation,
    CapabilityExecutor,
    ContextSnapshot,
    DeterministicPlanner,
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
