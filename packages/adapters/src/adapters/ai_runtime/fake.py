"""Deterministic in-memory fake of the AI Runtime boundary (v1.5 P0-08).

Implements ``audio_harness.ai_runtime.AIExecutionPort`` STRUCTURALLY for
tests and local development. The dependency-direction freeze
(``tests/test_boundary.py``) forbids importing ``audio_harness`` from
``adapters``, so the mirror types here follow the same discipline as
``audio_harness.contracts.canonical`` mirroring ``media_core``: identical
field names, identical validation semantics, zero imports, and a contract
suite (``tests/test_ai_runtime_port_contract.py`` +
``tests/test_ai_runtime_port_fake.py``) that fails loudly if the mirror drifts.

Determinism rules:

* no wall-clock, randomness, network or subprocess -- ever;
* the same request always yields the same result, including the minted
  ``ai_runtime_operation_id`` (``{prefix}:{operation_id}``);
* behaviour is configured per intent: explicit payload fixtures via
  ``responses``, fault injection via ``failures`` (``timeout`` /
  ``unavailable``); payloads that miss the declared ``required`` fields
  deterministically produce the ``invalid_output`` error kind;
* every call (successful or failed) is appended to ``calls`` for assertions.

This adapter intentionally contains NO routing, fallback, critic, judge,
consensus or multi-model orchestration: that belongs to the real AI Runtime,
behind the port, never on the Audio Platform side.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

__all__ = [
    "FakeAIExecution",
    "FakeAIExecutionError",
    "FakeAIExecutionResult",
    "FakeAIRuntimeInvalidOutputError",
    "FakeAIRuntimeTimeoutError",
    "FakeAIRuntimeUnavailableError",
    "FakeOperationRequest",
]

_FAILURE_KINDS: tuple[str, ...] = ("timeout", "unavailable")


def _assert_canonical(value: object, path: str = "payload") -> None:
    """Mirror of the harness canonical-JSON allowlist (strict, no imports).

    Same allow-list as ``audio_harness.contracts.canonical`` and
    ``media_core.canonical_data``: null, bool, int, finite float, str,
    sequences and string-keyed mappings only.
    """
    if value is None or isinstance(value, (bool, int, str)):
        return
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise ValueError(f"{path}: NaN and Infinity have no strict-JSON form")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path}: mapping keys must be strings")
            _assert_canonical(item, f"{path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _assert_canonical(item, f"{path}[{index}]")
        return
    raise ValueError(f"{path}: {type(value).__name__} has no strict-JSON form")


def _require_non_empty(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} must be a non-empty string")
    return value


@runtime_checkable
class FakeOperationRequest(Protocol):
    """Structural view of the port request the fake consumes.

    Mirrors ``audio_harness.ai_runtime.HarnessOperationRequest`` field for
    field; runtime ``isinstance`` checks against this Protocol verify that any
    port request satisfies what the fake reads.
    """

    operation_id: str
    trace_id: str
    intent: str
    goal: str
    harness_snapshot_id: str
    output_schema: Mapping[str, object]
    context: Mapping[str, object]
    allowed_capabilities: tuple[str, ...]
    evidence_refs: tuple[str, ...]


@dataclass(frozen=True)
class FakeAIExecutionResult:
    """Structural mirror of ``audio_harness.ai_runtime.AIExecutionResult``."""

    operation_id: str
    trace_id: str
    ai_runtime_operation_id: str
    intent: str
    payload: Mapping[str, object]


class FakeAIExecutionError(Exception):
    """Mirror of the port error base: same constructor, same ``kind`` idea."""

    kind: str = "execution_error"

    def __init__(self, message: str, *, operation_id: str, trace_id: str) -> None:
        super().__init__(message)
        self.operation_id = operation_id
        self.trace_id = trace_id


class FakeAIRuntimeTimeoutError(FakeAIExecutionError):
    kind = "timeout"


class FakeAIRuntimeInvalidOutputError(FakeAIExecutionError):
    kind = "invalid_output"


class FakeAIRuntimeUnavailableError(FakeAIExecutionError):
    kind = "unavailable"


_FAILURE_ERRORS: dict[str, type[FakeAIExecutionError]] = {
    "timeout": FakeAIRuntimeTimeoutError,
    "unavailable": FakeAIRuntimeUnavailableError,
}


@dataclass(frozen=True)
class FakeAICall:
    """One recorded execution attempt (payload on success, kind on failure)."""

    operation_id: str
    trace_id: str
    intent: str
    ai_runtime_operation_id: str
    payload: Mapping[str, object] | None = None
    error_kind: str | None = None


class FakeAIExecution:
    """Configurable, deterministic stand-in for the AI Runtime.

    ``responses`` maps intent -> payload fixture (validated canonical at
    construction); ``failures`` maps intent -> ``"timeout"`` or
    ``"unavailable"``. Intents with no configuration get a derived payload
    ``{field: f"{intent}:{field}"}`` over the declared required fields. All
    attempts are recorded in ``calls``.
    """

    def __init__(
        self,
        *,
        responses: Mapping[str, Mapping[str, object]] | None = None,
        failures: Mapping[str, str] | None = None,
        operation_id_prefix: str = "fake",
    ) -> None:
        self._prefix = _require_non_empty(operation_id_prefix, "operation_id_prefix")
        self._responses: dict[str, dict[str, object]] = {}
        for intent, payload in (responses or {}).items():
            key = _require_non_empty(intent, "responses intent")
            _assert_canonical(payload, f"responses[{intent!r}]")
            self._responses[key] = dict(payload)
        self._failures: dict[str, str] = {}
        for intent, kind in (failures or {}).items():
            key = _require_non_empty(intent, "failures intent")
            if kind not in _FAILURE_KINDS:
                raise ValueError(
                    f"unknown failure kind {kind!r} for intent {key!r}; "
                    f"expected one of {', '.join(_FAILURE_KINDS)}"
                )
            self._failures[key] = kind
        self.calls: list[FakeAICall] = []

    def execute(self, request: FakeOperationRequest) -> FakeAIExecutionResult:
        operation_id = _require_non_empty(request.operation_id, "request.operation_id")
        trace_id = _require_non_empty(request.trace_id, "request.trace_id")
        intent = _require_non_empty(request.intent, "request.intent")
        ai_runtime_operation_id = f"{self._prefix}:{operation_id}"
        required = self._required_fields(request)

        failure_kind = self._failures.get(intent)
        if failure_kind is not None:
            self._record(
                operation_id, trace_id, intent, ai_runtime_operation_id, None, failure_kind
            )
            raise _FAILURE_ERRORS[failure_kind](
                f"fake AI Runtime injected {failure_kind} for intent {intent!r}",
                operation_id=operation_id,
                trace_id=trace_id,
            )

        payload = self._responses.get(intent)
        if payload is None:
            payload = {name: f"{intent}:{name}" for name in required}
        missing = [name for name in required if name not in payload]
        if missing:
            self._record(
                operation_id, trace_id, intent, ai_runtime_operation_id, None, "invalid_output"
            )
            raise FakeAIRuntimeInvalidOutputError(
                f"fake AI Runtime output for intent {intent!r} misses required "
                f"fields: {', '.join(missing)}",
                operation_id=operation_id,
                trace_id=trace_id,
            )

        self._record(
            operation_id,
            trace_id,
            intent,
            ai_runtime_operation_id,
            dict(payload),
            None,
        )
        return FakeAIExecutionResult(
            operation_id=operation_id,
            trace_id=trace_id,
            ai_runtime_operation_id=ai_runtime_operation_id,
            intent=intent,
            payload=dict(payload),
        )

    def _record(
        self,
        operation_id: str,
        trace_id: str,
        intent: str,
        ai_runtime_operation_id: str,
        payload: Mapping[str, object] | None,
        error_kind: str | None,
    ) -> None:
        self.calls.append(
            FakeAICall(
                operation_id=operation_id,
                trace_id=trace_id,
                intent=intent,
                ai_runtime_operation_id=ai_runtime_operation_id,
                payload=payload,
                error_kind=error_kind,
            )
        )

    def _required_fields(self, request: FakeOperationRequest) -> tuple[str, ...]:
        """Mirror of ``audio_harness.ai_runtime.required_output_fields``."""
        schema = request.output_schema
        if not isinstance(schema, Mapping):
            raise ValueError("request.output_schema must be a mapping")
        required = schema.get("required")
        if required is None:
            return ()
        if not isinstance(required, (list, tuple)):
            raise ValueError("request.output_schema.required must be a sequence of field names")
        names = tuple(required)
        for name in names:
            if not isinstance(name, str) or not name:
                raise ValueError(
                    "request.output_schema.required entries must be non-empty "
                    f"strings, got {name!r}"
                )
        if len(set(names)) != len(names):
            raise ValueError("request.output_schema.required must not contain duplicates")
        return names
