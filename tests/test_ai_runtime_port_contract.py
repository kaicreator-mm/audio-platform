"""P0-08 AI Runtime adapter contract suite.

These are the tests ANY adapter of ``audio_harness.ai_runtime.AIExecutionPort``
must pass: the deterministic in-memory fake from ``packages/adapters`` is the
first registered factory; when a real AI Runtime contract exists, its adapter
registers another factory here and must pass UNCHANGED. Scenarios are expressed
purely in port terms (deterministic fixture, timeout, unavailable, invalid
structured output) -- never in provider or HTTP vocabulary (execution rules
3-4: no real contract, no guessed endpoint).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping
from typing import Any

import pytest
from adapters.ai_runtime import FakeAIExecution
from audio_harness.ai_runtime import (
    AIExecutionPort,
    HarnessOperationRequest,
    required_output_fields,
)
from audio_harness.contracts import assert_canonical_data

INTENT = "harness.test.operation"
OUTPUT_SCHEMA: Mapping[str, object] = {
    "required": ["loudness_target", "processing_plan"],
}
FIXTURE_PAYLOAD: Mapping[str, object] = {
    "loudness_target": -14.0,
    "processing_plan": ["eq", "compress"],
}


def a_request(**overrides: object) -> HarnessOperationRequest:
    fields: dict[str, object] = {
        "operation_id": "op-0001",
        "trace_id": "trace-0001",
        "intent": INTENT,
        "goal": "Produce a delivery QC verdict for the given context",
        "harness_snapshot_id": "harness.delivery-qc.1.0.0",
        "output_schema": OUTPUT_SCHEMA,
        "context": {"bpm_hint": 90},
        "allowed_capabilities": ("audio.analysis.measure-loudness",),
        "evidence_refs": ("ev-0001",),
    }
    fields.update(overrides)
    return HarnessOperationRequest(**fields)  # type: ignore[arg-type]


#: Port-level scenario -> factory configuration. A real adapter's factory maps
#: the SAME scenarios onto its own configuration seam, keeping this suite
#: adapter-agnostic.
SCENARIOS: dict[str, dict[str, Any]] = {
    "deterministic_default": {},
    "deterministic_fixture": {"responses": {INTENT: dict(FIXTURE_PAYLOAD)}},
    "timeout": {"failures": {INTENT: "timeout"}},
    "unavailable": {"failures": {INTENT: "unavailable"}},
    "invalid_output": {"responses": {INTENT: {"unexpected_field": 1}}},
}

Factory = Callable[[Mapping[str, Any]], object]

#: Register further (real) adapters here when their contract exists; the tests
#: below must pass unchanged for them.
ADAPTER_FACTORIES: dict[str, Factory] = {
    "fake": lambda scenario: FakeAIExecution(
        responses=scenario.get("responses"),
        failures=scenario.get("failures"),
    ),
}

FACTORY_NAMES = sorted(ADAPTER_FACTORIES)


def adapter_for(factory_name: str, scenario: str) -> object:
    return ADAPTER_FACTORIES[factory_name](SCENARIOS[scenario])


def execute_expecting_failure(adapter: object, request: HarnessOperationRequest) -> Exception:
    try:
        adapter.execute(request)  # type: ignore[attr-defined]
    except Exception as error:  # the adapter's error taxonomy is asserted below
        return error
    pytest.fail("adapter accepted a request whose scenario must fail")


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_adapter_satisfies_the_port(factory_name: str) -> None:
    assert isinstance(adapter_for(factory_name, "deterministic_default"), AIExecutionPort)


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_result_echoes_ids_and_is_repeatable_across_adapters(factory_name: str) -> None:
    request = a_request()
    first = adapter_for(factory_name, "deterministic_default").execute(request)  # type: ignore[attr-defined]
    second = adapter_for(factory_name, "deterministic_default").execute(request)  # type: ignore[attr-defined]
    for result in (first, second):
        assert result.operation_id == request.operation_id
        assert result.trace_id == request.trace_id
        assert result.intent == request.intent
        assert isinstance(result.ai_runtime_operation_id, str) and result.ai_runtime_operation_id
    assert dataclasses.asdict(first) == dataclasses.asdict(second)


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_structured_output_satisfies_the_declared_schema(factory_name: str) -> None:
    request = a_request()
    result = adapter_for(factory_name, "deterministic_default").execute(request)  # type: ignore[attr-defined]
    required = required_output_fields(request)
    assert required
    assert set(required) <= set(result.payload)
    assert_canonical_data(result.payload)


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_configured_fixture_passes_through_verbatim(factory_name: str) -> None:
    result = adapter_for(factory_name, "deterministic_fixture").execute(a_request())  # type: ignore[attr-defined]
    assert result.payload == FIXTURE_PAYLOAD


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_distinct_operations_get_distinct_runtime_ids(factory_name: str) -> None:
    adapter = adapter_for(factory_name, "deterministic_default")
    first = adapter.execute(a_request(operation_id="op-0001"))  # type: ignore[attr-defined]
    second = adapter.execute(a_request(operation_id="op-0002"))  # type: ignore[attr-defined]
    assert first.ai_runtime_operation_id != second.ai_runtime_operation_id


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_trace_id_is_propagated_verbatim(factory_name: str) -> None:
    result = adapter_for(factory_name, "deterministic_default").execute(  # type: ignore[attr-defined]
        a_request(trace_id="trace-abc-123")
    )
    assert result.trace_id == "trace-abc-123"


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_timeout_scenario_maps_to_kind_timeout(factory_name: str) -> None:
    request = a_request()
    error = execute_expecting_failure(adapter_for(factory_name, "timeout"), request)
    assert getattr(error, "kind", None) == "timeout"
    assert getattr(error, "operation_id", None) == request.operation_id
    assert getattr(error, "trace_id", None) == request.trace_id


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_unavailable_scenario_maps_to_kind_unavailable(factory_name: str) -> None:
    request = a_request()
    error = execute_expecting_failure(adapter_for(factory_name, "unavailable"), request)
    assert getattr(error, "kind", None) == "unavailable"
    assert getattr(error, "operation_id", None) == request.operation_id
    assert getattr(error, "trace_id", None) == request.trace_id


@pytest.mark.parametrize("factory_name", FACTORY_NAMES)
def test_invalid_structured_output_is_reported(factory_name: str) -> None:
    request = a_request()
    error = execute_expecting_failure(adapter_for(factory_name, "invalid_output"), request)
    assert getattr(error, "kind", None) == "invalid_output"
    assert getattr(error, "operation_id", None) == request.operation_id
    assert getattr(error, "trace_id", None) == request.trace_id
    for missing in required_output_fields(request):
        assert missing in str(error)
