"""P0-08 fake adapter specifics: determinism, call recording, mirror fidelity.

``packages/adapters`` may not import ``audio_harness`` (``tests/test_boundary.py``
dependency direction), so the fake mirrors the port's result/error shapes
STRUCTURALLY -- the same pattern ``audio_harness.contracts.canonical`` already
uses to mirror ``media_core`` without an import. These tests keep that mirror
honest, keep the fake deterministic for tests/dev, and keep the fake a pure
in-memory object (stdlib only, no network, no provider vocabulary).
"""

from __future__ import annotations

import ast
import dataclasses
from pathlib import Path
from typing import get_type_hints

import pytest
from adapters.ai_runtime import (
    FakeAIExecution,
    FakeAIExecutionError,
    FakeAIExecutionResult,
    FakeAIRuntimeInvalidOutputError,
    FakeAIRuntimeTimeoutError,
    FakeAIRuntimeUnavailableError,
    FakeOperationRequest,
)
from audio_harness.ai_runtime import (
    AIExecutionError,
    AIExecutionResult,
    AIRuntimeInvalidOutputError,
    AIRuntimeTimeoutError,
    AIRuntimeUnavailableError,
    HarnessOperationRequest,
)
from audio_harness.contracts import assert_canonical_data

REPO_ROOT = Path(__file__).resolve().parents[1]
FAKE_PACKAGE_DIR = REPO_ROOT / "packages" / "adapters" / "src" / "adapters" / "ai_runtime"

INTENT = "harness.test.operation"
REQUIRED = ("loudness_target", "processing_plan")


def a_request(**overrides: object) -> HarnessOperationRequest:
    fields: dict[str, object] = {
        "operation_id": "op-0001",
        "trace_id": "trace-0001",
        "intent": INTENT,
        "goal": "Produce a delivery QC verdict for the given context",
        "harness_snapshot_id": "harness.delivery-qc.1.0.0",
        "output_schema": {"required": list(REQUIRED)},
    }
    fields.update(overrides)
    return HarnessOperationRequest(**fields)  # type: ignore[arg-type]


def test_fake_result_mirrors_the_port_result_fields() -> None:
    port_fields = [f.name for f in dataclasses.fields(AIExecutionResult)]
    fake_fields = [f.name for f in dataclasses.fields(FakeAIExecutionResult)]
    assert port_fields == fake_fields


def test_fake_request_protocol_mirrors_the_port_request_fields() -> None:
    port_fields = {f.name for f in dataclasses.fields(HarnessOperationRequest)}
    protocol_fields = set(get_type_hints(FakeOperationRequest))
    assert port_fields == protocol_fields


def test_fake_error_kinds_mirror_the_port_taxonomy() -> None:
    pairs = (
        (FakeAIRuntimeTimeoutError, AIRuntimeTimeoutError, "timeout"),
        (FakeAIRuntimeInvalidOutputError, AIRuntimeInvalidOutputError, "invalid_output"),
        (FakeAIRuntimeUnavailableError, AIRuntimeUnavailableError, "unavailable"),
    )
    for fake_type, port_type, kind in pairs:
        assert issubclass(fake_type, FakeAIExecutionError)
        assert issubclass(port_type, AIExecutionError)
        fake_error = fake_type("boom", operation_id="op-1", trace_id="t-1")
        port_error = port_type("boom", operation_id="op-1", trace_id="t-1")
        assert fake_error.kind == port_error.kind == kind
        assert fake_error.operation_id == port_error.operation_id
        assert fake_error.trace_id == port_error.trace_id


def test_port_request_satisfies_the_fake_structural_protocol() -> None:
    assert isinstance(a_request(), FakeOperationRequest)


def test_default_payload_is_derived_deterministically() -> None:
    fake = FakeAIExecution()
    first = fake.execute(a_request())
    second = FakeAIExecution().execute(a_request())
    assert first.payload == {name: f"{INTENT}:{name}" for name in REQUIRED}
    assert first.payload == second.payload
    assert first.ai_runtime_operation_id == second.ai_runtime_operation_id
    assert first.ai_runtime_operation_id == "fake:op-0001"


def test_operations_id_schemes_are_configurable_but_stable() -> None:
    fake = FakeAIExecution(operation_id_prefix="airtest")
    result = fake.execute(a_request())
    assert result.ai_runtime_operation_id == "airtest:op-0001"


def test_calls_are_recorded_for_assertions() -> None:
    fake = FakeAIExecution()
    assert fake.calls == []
    result = fake.execute(a_request())
    assert len(fake.calls) == 1
    recorded = fake.calls[0]
    assert recorded.operation_id == "op-0001"
    assert recorded.trace_id == "trace-0001"
    assert recorded.intent == INTENT
    assert recorded.ai_runtime_operation_id == result.ai_runtime_operation_id
    assert recorded.payload == result.payload
    assert recorded.error_kind is None


def test_failed_calls_are_recorded_with_their_kind() -> None:
    fake = FakeAIExecution(failures={INTENT: "timeout"})
    with pytest.raises(FakeAIRuntimeTimeoutError) as excinfo:
        fake.execute(a_request())
    assert excinfo.value.kind == "timeout"
    assert excinfo.value.operation_id == "op-0001"
    assert excinfo.value.trace_id == "trace-0001"
    assert len(fake.calls) == 1
    assert fake.calls[0].error_kind == "timeout"
    assert fake.calls[0].payload is None


def test_missing_required_fields_raise_invalid_output() -> None:
    fake = FakeAIExecution(responses={INTENT: {"unexpected_field": 1}})
    with pytest.raises(FakeAIRuntimeInvalidOutputError) as excinfo:
        fake.execute(a_request())
    assert excinfo.value.kind == "invalid_output"
    for name in REQUIRED:
        assert name in str(excinfo.value)


def test_constructor_rejects_unknown_failure_kinds() -> None:
    with pytest.raises(ValueError):
        FakeAIExecution(failures={INTENT: "exploded"})


def test_constructor_rejects_non_canonical_fixture_payloads() -> None:
    with pytest.raises(ValueError):
        FakeAIExecution(responses={INTENT: {"plan": {1, 2}}})


def test_schema_without_required_fields_yields_empty_payload() -> None:
    fake = FakeAIExecution()
    result = fake.execute(a_request(output_schema={"type": "object"}))
    assert result.payload == {}


def test_fixture_payloads_pass_through_and_stay_canonical() -> None:
    payload = {
        "loudness_target": -14.0,
        "processing_plan": ["eq", "compress"],
        "notes": None,
        "meta": {"gate": True, "count": 2},
    }
    result = FakeAIExecution(responses={INTENT: payload}).execute(a_request())
    assert result.payload == payload
    assert assert_canonical_data(result.payload) is None


def test_fake_modules_never_import_audio_harness() -> None:
    offenders: list[str] = []
    for path in sorted(FAKE_PACKAGE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            for name in names:
                if name.split(".")[0] == "audio_harness":
                    offenders.append(f"{path.name} -> {name}")
    assert offenders == []
