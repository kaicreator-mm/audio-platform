"""Frozen vocabularies of the Harness domain (PRD-v1.5.0 sections 9-12, 27-29).

Every name here is load-bearing: downstream tasks compile, persist, evaluate
and render against these exact values. Changing a member is a contract version
bump (ADR-0033), not a refactor.

The core type-safety invariant (PRD section 9, ADR hard invariant 8):

* ``Standard``/``Constraint`` are the only HARD facts; ``Rule``-like authority
  is expressed by binding rule ids to a small set of rule-bearing kinds.
* ``Pattern`` / ``Convention`` / ``Preference`` / ``CreativeException`` /
  ``Heuristic`` / ``Example`` are soft: they generate candidates, context or
  preference -- they NEVER auto-execute and NEVER become Rules.
"""

from __future__ import annotations

from enum import Enum, StrEnum
from typing import TypeVar

from .errors import ContractValidationError

E = TypeVar("E", bound=Enum)


class PrimitiveKind(StrEnum):
    """The 16 Harness primitive kinds (PRD sections 8-9, 27)."""

    WORKFLOW = "workflow"
    TECHNIQUE = "technique"
    PATTERN = "pattern"
    DECISION_MODEL = "decision_model"
    CONSTRAINT = "constraint"
    STANDARD = "standard"
    HEURISTIC = "heuristic"
    CONVENTION = "convention"
    PREFERENCE = "preference"
    CREATIVE_EXCEPTION = "creative_exception"
    VALIDATION = "validation"
    CHECKLIST = "checklist"
    FAILURE_MODE = "failure_mode"
    REMEDIATION = "remediation"
    ANTI_PATTERN = "anti_pattern"
    EXAMPLE = "example"


class Authority(StrEnum):
    """How a primitive may act; constrained per kind by KIND_ALLOWED_AUTHORITIES."""

    HARD = "hard"
    CONDITIONAL = "conditional"
    SUGGESTION = "suggestion"
    CANDIDATE = "candidate"
    CONTEXT = "context"
    PREFERENCE = "preference"
    CREATIVE_EXCEPTION = "creative_exception"
    PROCEDURAL = "procedural"
    DESCRIPTIVE = "descriptive"


#: Authorities that may cause or gate execution.
EXECUTABLE_AUTHORITIES: frozenset[Authority] = frozenset({Authority.HARD, Authority.CONDITIONAL})

#: Kind -> allowed Authority. A kind can never carry an authority outside its
#: row; in particular soft kinds can never gain HARD/CONDITIONAL.
KIND_ALLOWED_AUTHORITIES: dict[PrimitiveKind, frozenset[Authority]] = {
    PrimitiveKind.WORKFLOW: frozenset({Authority.PROCEDURAL}),
    PrimitiveKind.TECHNIQUE: frozenset({Authority.CONDITIONAL, Authority.SUGGESTION}),
    PrimitiveKind.PATTERN: frozenset({Authority.CANDIDATE}),
    PrimitiveKind.DECISION_MODEL: frozenset({Authority.PROCEDURAL}),
    PrimitiveKind.CONSTRAINT: frozenset({Authority.HARD}),
    PrimitiveKind.STANDARD: frozenset({Authority.HARD}),
    PrimitiveKind.HEURISTIC: frozenset({Authority.SUGGESTION}),
    PrimitiveKind.CONVENTION: frozenset({Authority.CONTEXT}),
    PrimitiveKind.PREFERENCE: frozenset({Authority.PREFERENCE}),
    PrimitiveKind.CREATIVE_EXCEPTION: frozenset({Authority.CREATIVE_EXCEPTION}),
    PrimitiveKind.VALIDATION: frozenset({Authority.PROCEDURAL}),
    PrimitiveKind.CHECKLIST: frozenset({Authority.PROCEDURAL}),
    PrimitiveKind.FAILURE_MODE: frozenset({Authority.DESCRIPTIVE}),
    PrimitiveKind.REMEDIATION: frozenset({Authority.SUGGESTION}),
    PrimitiveKind.ANTI_PATTERN: frozenset({Authority.DESCRIPTIVE}),
    PrimitiveKind.EXAMPLE: frozenset({Authority.DESCRIPTIVE}),
}

#: Kinds that may reference rules at all. Pattern/Convention/Preference/
#: CreativeException/Heuristic/Example are structurally incapable of binding
#: rules, so a Pattern can never quietly become a Rule (ADR hard invariant 8).
RULE_BEARING_KINDS: frozenset[PrimitiveKind] = frozenset(
    {
        PrimitiveKind.CONSTRAINT,
        PrimitiveKind.STANDARD,
        PrimitiveKind.TECHNIQUE,
    }
)


class LifecycleStatus(StrEnum):
    """Unified primitive/version lifecycle (PRD section 11)."""

    DRAFT = "draft"
    PROPOSED = "proposed"
    REVIEWED = "reviewed"
    VALIDATED = "validated"
    SHADOW = "shadow"
    ACTIVE = "active"
    DEPRECATED = "deprecated"


#: Frozen lifecycle edges. ACTIVE is reachable ONLY from SHADOW: a proposal can
#: never become ACTIVE directly (ADR hard invariant 1, dx/cairn boundary).
ALLOWED_LIFECYCLE_TRANSITIONS: dict[LifecycleStatus, frozenset[LifecycleStatus]] = {
    LifecycleStatus.DRAFT: frozenset({LifecycleStatus.PROPOSED}),
    LifecycleStatus.PROPOSED: frozenset({LifecycleStatus.REVIEWED, LifecycleStatus.DEPRECATED}),
    LifecycleStatus.REVIEWED: frozenset({LifecycleStatus.VALIDATED, LifecycleStatus.DEPRECATED}),
    LifecycleStatus.VALIDATED: frozenset({LifecycleStatus.SHADOW, LifecycleStatus.DEPRECATED}),
    LifecycleStatus.SHADOW: frozenset({LifecycleStatus.ACTIVE, LifecycleStatus.DEPRECATED}),
    LifecycleStatus.ACTIVE: frozenset({LifecycleStatus.DEPRECATED}),
    LifecycleStatus.DEPRECATED: frozenset(),
}


class ExecutionMode(StrEnum):
    """Per-operation execution policy (PRD section 29). New harnesses default
    to ASSISTED; they must never default to AUTO."""

    ADVISORY = "advisory"
    ASSISTED = "assisted"
    AUTO_WITH_GATES = "auto_with_gates"
    RULE_AUTOMATED = "rule_automated"


DEFAULT_EXECUTION_MODE = ExecutionMode.ASSISTED


class AliasKind(StrEnum):
    """Mutable registry aliases (MLflow-style); an operation pins the concrete
    version it resolved once and never follows alias movement."""

    ACTIVE = "active"
    SHADOW = "shadow"
    CANDIDATE = "candidate"


class RiskLevel(StrEnum):
    """Coarse risk grade used by filtering, gating and review priority."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ReviewDecision(StrEnum):
    """Authoring-side review outcomes (registry state, never a payload field)."""

    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"


class SourceKind(StrEnum):
    """Provenance source categories (PRD section 13.2). Every authoritative
    fact must be traceable to one of these via a SourceRef."""

    STANDARD = "standard"
    TEXTBOOK = "textbook"
    COURSE = "course"
    PLUGIN_DOC = "plugin_doc"
    OPEN_SOURCE = "open_source"
    EXPERT_NOTE = "expert_note"
    PRODUCTION_EVIDENCE = "production_evidence"
    ARTICLE = "article"
    INTERVIEW = "interview"


def coerce_enum(enum_cls: type[E], value: object, what: str) -> E:
    """Accept an enum member or its exact value string; reject everything else.

    ``ContractValidationError`` subclasses ``ValueError`` so callers can catch
    either the contract error or the plain ``ValueError`` of a bad enum value.
    """
    if isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except ValueError:
        members = ", ".join(str(m.value) for m in enum_cls)
        raise ContractValidationError(
            f"unknown {what}: {value!r} (expected one of: {members})"
        ) from None
