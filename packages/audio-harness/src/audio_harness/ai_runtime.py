"""The ONE generic LLM-orchestration boundary of the platform (v1.5 P0-08).

``01_ARCHITECTURE_DECISIONS.md`` A11/A12 and ``00_L2_ARCHITECTURE_EVIDENCE.md``
section 15 fix the split of responsibilities:

* Audio Platform submits: goal, audio context, the PINNED harness snapshot id,
  allowed capabilities, evidence references and the declared output schema.
* The AI Runtime owns: model selection, weak/strong mapping, critic, judge,
  consensus and escalation. NONE of that policy may appear port-side, in this
  package, or anywhere else in Audio Platform code.

No real AI Runtime contract exists in-repo, so per execution rules 3-4 this
module ships the typed Port ONLY (a deterministic in-memory fake lives in
``packages/adapters/src/adapters/ai_runtime/`` and passes the same contract
suite, ``tests/test_ai_runtime_port_contract.py``). The port models intents and
structured results -- never endpoints, URLs, request fields or auth protocols.

Trace/operation ids are PROPAGATED verbatim across the seam (the OpenTelemetry
correlation idea, Apache-2.0, applied without an OTel dependency). Telemetry
never replaces business Evidence: ``AIExecutionResult.ai_runtime_operation_id``
is the value callers record in ``contracts.OperationEvidence``.

This module is NOT part of the frozen P0-02 ``audio_harness.contracts`` surface;
it may evolve with the real AI Runtime contract without a contracts-version
bump. Treat renames here as port-breaking for downstream tasks (P0-04 optional
candidate selection, P1-02 planner/executor, P1-03 evidence integration).

Framework-neutral by ADR-0033: stdlib only, no workspace imports outside
``audio_harness.contracts``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from .contracts import ContractValidationError, assert_canonical_data
from .contracts.common import _identifier, _non_empty, _tokens

__all__ = [
    "AI_ERROR_KINDS",
    "AIExecutionError",
    "AIExecutionPort",
    "AIExecutionResult",
    "AIRuntimeInvalidOutputError",
    "AIRuntimeTimeoutError",
    "AIRuntimeUnavailableError",
    "HarnessOperationRequest",
    "required_output_fields",
]

#: Stable machine-readable failure kinds. Adapters map their own transport /
#: provider failures onto exactly these; use-case code branches on ``kind`` (or
#: catches the typed subclasses) instead of provider vocabulary.
AI_ERROR_KINDS: tuple[str, ...] = ("timeout", "invalid_output", "unavailable")


class AIExecutionError(Exception):
    """Base failure at the AI Runtime seam.

    Carries the propagated ids so use-case code can record the failure against
    the right operation and trace without unwrapping provider exceptions.
    """

    kind: str = "execution_error"

    def __init__(self, message: str, *, operation_id: str, trace_id: str) -> None:
        super().__init__(message)
        self.operation_id = operation_id
        self.trace_id = trace_id


class AIRuntimeTimeoutError(AIExecutionError):
    """The runtime did not produce a result in its allowed budget."""

    kind = "timeout"


class AIRuntimeInvalidOutputError(AIExecutionError):
    """The runtime's output violates the declared structured-output contract."""

    kind = "invalid_output"


class AIRuntimeUnavailableError(AIExecutionError):
    """The runtime (or a capability it needs) is unreachable or refused."""

    kind = "unavailable"


@dataclass(frozen=True)
class HarnessOperationRequest:
    """What Audio Platform submits to the AI Runtime (L2 section 15).

    ``operation_id`` and ``trace_id`` are the caller's harness operation and
    trace identities, propagated verbatim and echoed in the result; the runtime
    mints its own ``ai_runtime_operation_id`` in the result. ``intent`` is a
    caller-owned vocabulary string (e.g. the resolver's bounded candidate
    selection or a planner step) -- the port does not interpret it.
    ``output_schema`` declares the structured-output contract; the port-side
    recognized subset is the ``"required"`` field-name list (see
    :func:`required_output_fields`); any further keys pass through opaquely and
    belong to the real AI Runtime contract. Mappings are copied on
    construction; treat them as read-only afterwards.
    """

    operation_id: str
    trace_id: str
    intent: str
    goal: str
    harness_snapshot_id: str
    output_schema: Mapping[str, object]
    context: Mapping[str, object] = field(default_factory=dict)
    allowed_capabilities: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _identifier(self.operation_id, "ai_runtime.request.operation_id")
        _non_empty(self.trace_id, "ai_runtime.request.trace_id")
        _non_empty(self.intent, "ai_runtime.request.intent")
        _non_empty(self.goal, "ai_runtime.request.goal")
        _identifier(self.harness_snapshot_id, "ai_runtime.request.harness_snapshot_id")
        if not isinstance(self.output_schema, Mapping) or not self.output_schema:
            raise ContractValidationError(
                "ai_runtime.request.output_schema must be a non-empty mapping"
            )
        if not isinstance(self.context, Mapping):
            raise ContractValidationError("ai_runtime.request.context must be a mapping")
        assert_canonical_data(self.output_schema, "ai_runtime.request.output_schema")
        assert_canonical_data(self.context, "ai_runtime.request.context")
        object.__setattr__(self, "output_schema", dict(self.output_schema))
        object.__setattr__(self, "context", dict(self.context))
        object.__setattr__(
            self,
            "allowed_capabilities",
            _tokens(self.allowed_capabilities, "ai_runtime.request.allowed_capabilities"),
        )
        object.__setattr__(
            self, "evidence_refs", _tokens(self.evidence_refs, "ai_runtime.request.evidence_refs")
        )


@dataclass(frozen=True)
class AIExecutionResult:
    """Structured outcome of one AI Runtime execution.

    ``operation_id`` / ``trace_id`` / ``intent`` echo the request; the runtime
    assigns ``ai_runtime_operation_id`` (non-empty, unique per operation) and
    callers persist it in ``contracts.OperationEvidence.ai_runtime_operation_id``
    -- that field is OPTIONAL precisely because deterministic rule-only
    operations never call this port. ``payload`` is the structured output; it
    must be strict canonical JSON and satisfy the request's declared schema
    (adapters raise :class:`AIRuntimeInvalidOutputError` when it cannot).
    """

    operation_id: str
    trace_id: str
    ai_runtime_operation_id: str
    intent: str
    payload: Mapping[str, object]

    def __post_init__(self) -> None:
        _identifier(self.operation_id, "ai_runtime.result.operation_id")
        _non_empty(self.trace_id, "ai_runtime.result.trace_id")
        _non_empty(self.ai_runtime_operation_id, "ai_runtime.result.ai_runtime_operation_id")
        _non_empty(self.intent, "ai_runtime.result.intent")
        if not isinstance(self.payload, Mapping):
            raise ContractValidationError("ai_runtime.result.payload must be a mapping")
        assert_canonical_data(self.payload, "ai_runtime.result.payload")
        object.__setattr__(self, "payload", dict(self.payload))


def required_output_fields(request: HarnessOperationRequest) -> tuple[str, ...]:
    """The port-recognized subset of ``request.output_schema``.

    Returns the declared ``"required"`` field names (empty when the schema
    declares none). Adapters MUST satisfy these fields in ``payload`` or raise
    :class:`AIRuntimeInvalidOutputError`. The rest of the schema dialect is
    opaque here on purpose: inventing it would mean guessing the real AI
    Runtime contract.
    """
    required = request.output_schema.get("required")
    if required is None:
        return ()
    if not isinstance(required, (list, tuple)):
        raise ContractValidationError(
            "ai_runtime.request.output_schema.required must be a sequence of field names"
        )
    names = tuple(required)
    for name in names:
        if not isinstance(name, str) or not name:
            raise ContractValidationError(
                f"ai_runtime.request.output_schema.required entries must be non-empty "
                f"strings, got {name!r}"
            )
    if len(set(names)) != len(names):
        raise ContractValidationError(
            "ai_runtime.request.output_schema.required must not contain duplicates"
        )
    return names


@runtime_checkable
class AIExecutionPort(Protocol):
    """The single seam Audio Platform may use for generic LLM work.

    Implementations live behind adapters (the deterministic fake today; a real
    AI Runtime client behind its future contract). One request in, one
    structured result out; failure mapping contract:

    * the runtime could not finish in budget -> :class:`AIRuntimeTimeoutError`;
    * the output violates the declared schema -> :class:`AIRuntimeInvalidOutputError`;
    * the runtime/capability is unreachable or refused ->
      :class:`AIRuntimeUnavailableError`;

    every error preserves ``operation_id``/``trace_id`` and a stable ``kind``.
    Implementations MUST NOT add routing, fallback, critic, judge, consensus or
    any multi-model orchestration on the Audio Platform side of this seam.
    """

    def execute(self, request: HarnessOperationRequest) -> AIExecutionResult: ...
