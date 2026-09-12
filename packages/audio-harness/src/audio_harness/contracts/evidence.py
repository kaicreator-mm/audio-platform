"""Harness execution evidence DTO (PRD sections 16.1, 33-34; L2 section 6).

Extends the v1.4 Evidence idea with the Harness chain of custody: every
Harness-driven operation can answer WHICH snapshot, WHICH AI runtime operation,
WHAT was observed/decided/executed/validated and WHO overrode what. The record
is append-only by construction (frozen, canonical, hashable).

It is deliberately a DTO, not a persistence schema: P0-09/P0-14 map it onto the
existing Evidence/read-model infrastructure without a second event store.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .canonical import assert_canonical_data
from .common import _identifier, _non_empty, _timestamp
from .errors import ContractValidationError
from .vocabularies import coerce_enum

#: The evidence sections of the chain (L2 section 6). Order is part of the
#: contract: payloads always carry every section key.
EVIDENCE_SECTIONS: tuple[str, ...] = (
    "inputs",
    "observations",
    "decisions",
    "tool_calls",
    "outputs",
    "validations",
    "human_overrides",
)


class EvidenceOutcome(StrEnum):
    """Terminal states of a Harness-driven operation (PRD section 19:
    Complete / Iterate / Escalate, plus failure and cancellation)."""

    COMPLETED = "completed"
    ITERATED = "iterated"
    ESCALATED = "escalated"
    FAILED = "failed"
    CANCELLED = "cancelled"


def _validate_section(
    entries: object, section: str, operation_id: str
) -> tuple[Mapping[str, object], ...]:
    if not isinstance(entries, (tuple, list)):
        raise ContractValidationError(
            f"evidence {operation_id}: section {section!r} must be a sequence"
        )
    out: list[Mapping[str, object]] = []
    for i, entry in enumerate(entries):
        if not isinstance(entry, Mapping):
            raise ContractValidationError(
                f"evidence {operation_id}: {section}[{i}] must be a mapping"
            )
        assert_canonical_data(entry, f"evidence({operation_id}).{section}[{i}]")
        out.append(dict(entry))
    return tuple(out)


@dataclass(frozen=True)
class OperationEvidence:
    """One operation's full Harness evidence chain (L2 section 6).

    ``harness_snapshot_id`` is mandatory: production can only run against a
    pinned snapshot. ``ai_runtime_operation_id`` is optional because an
    operation may run entirely on deterministic rules without AI involvement.
    Section entries are free-form canonical JSON mappings -- the chain's SHAPE
    is frozen, its content is domain data.
    """

    operation_id: str
    trace_id: str
    harness_snapshot_id: str
    outcome: EvidenceOutcome
    created_at: str
    inputs: tuple[Mapping[str, object], ...] = ()
    observations: tuple[Mapping[str, object], ...] = ()
    decisions: tuple[Mapping[str, object], ...] = ()
    tool_calls: tuple[Mapping[str, object], ...] = ()
    outputs: tuple[Mapping[str, object], ...] = ()
    validations: tuple[Mapping[str, object], ...] = ()
    human_overrides: tuple[Mapping[str, object], ...] = ()
    ai_runtime_operation_id: str | None = None

    def __post_init__(self) -> None:
        _identifier(self.operation_id, "operation_id")
        _non_empty(self.trace_id, "trace_id")
        _identifier(self.harness_snapshot_id, "harness_snapshot_id")
        object.__setattr__(
            self, "outcome", coerce_enum(EvidenceOutcome, self.outcome, "evidence outcome")
        )
        _timestamp(self.created_at, "evidence.created_at")
        for section in EVIDENCE_SECTIONS:
            object.__setattr__(
                self,
                section,
                _validate_section(getattr(self, section), section, self.operation_id),
            )
        if self.ai_runtime_operation_id is not None:
            _non_empty(self.ai_runtime_operation_id, "ai_runtime_operation_id")
