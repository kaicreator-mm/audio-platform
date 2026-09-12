"""P0-08 port unit tests: request/result validation and the error taxonomy.

``audio_harness.ai_runtime`` is the ONE generic LLM-orchestration boundary
(``01_ARCHITECTURE_DECISIONS.md`` A11/A12; ``00_L2_ARCHITECTURE_EVIDENCE.md``
section 15). The port models intents and structured results only -- no
endpoint, provider, routing, critic, judge, consensus or fallback vocabulary
may appear here. It sits beside (not inside) the frozen P0-02
``audio_harness.contracts`` surface and reuses its validation helpers and the
canonical-JSON rule so the same data discipline holds at this seam.
"""

from __future__ import annotations

import dataclasses

import pytest
from audio_harness.ai_runtime import (
    AI_ERROR_KINDS,
    AIExecutionError,
    AIExecutionPort,
    AIExecutionResult,
    AIRuntimeInvalidOutputError,
    AIRuntimeTimeoutError,
    AIRuntimeUnavailableError,
    HarnessOperationRequest,
    required_output_fields,
)
from audio_harness.contracts import CanonicalizationError, ContractValidationError


def a_request(**overrides: object) -> HarnessOperationRequest:
    fields: dict[str, object] = {
        "operation_id": "op-0001",
        "trace_id": "trace-0001",
        "intent": "harness.test.operation",
        "goal": "Produce a delivery QC verdict for the given context",
        "harness_snapshot_id": "harness.delivery-qc.1.0.0",
        "output_schema": {"required": ["loudness_target", "processing_plan"]},
    }
    fields.update(overrides)
    return HarnessOperationRequest(**fields)  # type: ignore[arg-type]


def a_result(**overrides: object) -> AIExecutionResult:
    fields: dict[str, object] = {
        "operation_id": "op-0001",
        "trace_id": "trace-0001",
        "ai_runtime_operation_id": "fake:op-0001",
        "intent": "harness.test.operation",
        "payload": {"loudness_target": -14.0, "processing_plan": ["eq", "compress"]},
    }
    fields.update(overrides)
    return AIExecutionResult(**fields)  # type: ignore[arg-type]


def test_request_defaults_are_empty() -> None:
    request = a_request()
    assert request.context == {}
    assert request.allowed_capabilities == ()
    assert request.evidence_refs == ()


def test_request_is_frozen_and_detached_from_caller_data() -> None:
    context: dict[str, object] = {"bpm_hint": 90}
    schema: dict[str, object] = {"required": ["loudness_target"]}
    request = a_request(context=context, output_schema=schema)
    context["bpm_hint"] = 120
    schema["required"] = ["other_field"]
    assert request.context == {"bpm_hint": 90}
    assert request.output_schema == {"required": ["loudness_target"]}
    with pytest.raises(dataclasses.FrozenInstanceError):
        request.goal = "mutated"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("field_name", "bad_value", "expected_error"),
    [
        ("operation_id", "OP-0001", ContractValidationError),
        ("operation_id", "", ContractValidationError),
        ("trace_id", "", ContractValidationError),
        ("trace_id", "   ", ContractValidationError),
        ("intent", "", ContractValidationError),
        ("goal", "", ContractValidationError),
        ("harness_snapshot_id", "not a snapshot id", ContractValidationError),
        ("output_schema", {}, ContractValidationError),
        ("output_schema", None, ContractValidationError),
        ("allowed_capabilities", ("dup", "dup"), ContractValidationError),
        ("allowed_capabilities", ("UPPER",), ContractValidationError),
        ("evidence_refs", ("with space",), ContractValidationError),
    ],
)
def test_request_rejects_bad_fields(
    field_name: str, bad_value: object, expected_error: type[Exception]
) -> None:
    with pytest.raises(expected_error):
        a_request(**{field_name: bad_value})


def test_request_rejects_non_canonical_payloads() -> None:
    with pytest.raises(CanonicalizationError):
        a_request(context={"hints": {1, 2}})
    with pytest.raises(CanonicalizationError):
        a_request(output_schema={"required": ["a"], "opaque": object()})


def test_required_output_fields_extracts_the_recognized_subset() -> None:
    request = a_request(output_schema={"required": ["a.b", "c"]})
    assert required_output_fields(request) == ("a.b", "c")
    assert required_output_fields(a_request(output_schema={"type": "object"})) == ()


@pytest.mark.parametrize(
    "schema",
    [
        {"required": "loudness_target"},  # not a sequence
        {"required": ["dup", "dup"]},  # duplicates
        {"required": [""]},  # empty field name
        {"required": [42]},  # non-string field name
    ],
)
def test_required_output_fields_rejects_malformed_declarations(schema: object) -> None:
    request = a_request(output_schema=schema)  # type: ignore[arg-type]
    with pytest.raises(ContractValidationError):
        required_output_fields(request)


def test_result_echoes_ids_and_is_frozen() -> None:
    result = a_result()
    assert result.operation_id == "op-0001"
    assert result.trace_id == "trace-0001"
    assert result.ai_runtime_operation_id == "fake:op-0001"
    assert result.intent == "harness.test.operation"
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.payload = {}  # type: ignore[misc]


@pytest.mark.parametrize(
    ("field_name", "bad_value", "expected_error"),
    [
        ("operation_id", "OP-0001", ContractValidationError),
        ("trace_id", "", ContractValidationError),
        ("ai_runtime_operation_id", "", ContractValidationError),
        ("intent", "", ContractValidationError),
        ("payload", ["not", "a", "mapping"], ContractValidationError),
    ],
)
def test_result_rejects_bad_fields(
    field_name: str, bad_value: object, expected_error: type[Exception]
) -> None:
    with pytest.raises(expected_error):
        a_result(**{field_name: bad_value})  # type: ignore[arg-type]


def test_result_rejects_non_canonical_payload() -> None:
    with pytest.raises(CanonicalizationError):
        a_result(payload={"plan": {"steps": {object()}}})


def test_result_allows_empty_payload_for_schemas_without_required_fields() -> None:
    result = a_result(payload={})
    assert result.payload == {}


def test_error_taxonomy_kinds_and_hierarchy() -> None:
    assert AI_ERROR_KINDS == ("timeout", "invalid_output", "unavailable")
    for error_type, kind in (
        (AIRuntimeTimeoutError, "timeout"),
        (AIRuntimeInvalidOutputError, "invalid_output"),
        (AIRuntimeUnavailableError, "unavailable"),
    ):
        assert issubclass(error_type, AIExecutionError)
        assert error_type.kind == kind
        error = error_type("boom", operation_id="op-0001", trace_id="trace-0001")
        assert error.kind == kind
        assert error.operation_id == "op-0001"
        assert error.trace_id == "trace-0001"


def test_port_is_a_runtime_checkable_protocol() -> None:
    class Satisfies:
        def execute(self, request: HarnessOperationRequest) -> AIExecutionResult:
            raise AssertionError("not called")

    class DoesNotSatisfy:
        def run(self, request: HarnessOperationRequest) -> AIExecutionResult:
            raise AssertionError("not called")

    assert isinstance(Satisfies(), AIExecutionPort)
    assert not isinstance(DoesNotSatisfy(), AIExecutionPort)
