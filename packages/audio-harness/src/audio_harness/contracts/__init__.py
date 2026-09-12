"""``audio_harness.contracts`` -- the frozen v1.5 Harness contract surface.

This module IS the P0-02 freeze (see ``docs/contracts/harness-contracts.md``
and ADR-0033). Import contract types from here, not from submodules, so the
payload/schema registry is always wired.
"""

from __future__ import annotations

from .canonical import (
    assert_canonical_data,
    canonical_json_bytes,
    content_hash,
)
from .common import AUTHORING_ONLY_FIELDS
from .errors import (
    CanonicalizationError,
    ContractValidationError,
    LifecycleViolation,
    SchemaVersionError,
)
from .evidence import EVIDENCE_SECTIONS, EvidenceOutcome, OperationEvidence
from .formspec import (
    FORBIDDEN_PRESENTATION_KEYS,
    VALUE_TYPES,
    FormField,
    FormOption,
    FormSpec,
    FormWidget,
)
from .payload import (
    CONTRACTS_VERSION,
    SCHEMA_ALIAS,
    SCHEMA_APPLICABILITY,
    SCHEMA_FORM_FIELD,
    SCHEMA_FORM_OPTION,
    SCHEMA_FORMSPEC,
    SCHEMA_OPERATION_EVIDENCE,
    SCHEMA_PACKAGE,
    SCHEMA_PRIMITIVE,
    SCHEMA_RESOLVED_PRIMITIVE,
    SCHEMA_REVIEW_METADATA,
    SCHEMA_RULE,
    SCHEMA_SNAPSHOT,
    SCHEMA_SOURCE_REF,
    SCHEMA_VERSION,
    contract_field_names,
    from_payload,
    schema_id_of,
    to_payload,
)
from .records import (
    Applicability,
    HarnessAlias,
    HarnessPackage,
    HarnessPrimitive,
    HarnessSnapshot,
    HarnessVersion,
    ResolvedPrimitive,
    ReviewMetadata,
    SourceRef,
)
from .rules_ast import (
    MAX_AST_DEPTH,
    MAX_AST_NODES,
    RULE_OPERATORS,
    MissingInputPolicy,
    Rule,
    RuleOperator,
    RuleSeverity,
    validate_rule_condition,
)
from .schemas import CONTRACT_SCHEMAS
from .vocabularies import (
    ALLOWED_LIFECYCLE_TRANSITIONS,
    DEFAULT_EXECUTION_MODE,
    EXECUTABLE_AUTHORITIES,
    KIND_ALLOWED_AUTHORITIES,
    RULE_BEARING_KINDS,
    AliasKind,
    Authority,
    ExecutionMode,
    LifecycleStatus,
    PrimitiveKind,
    ReviewDecision,
    RiskLevel,
    SourceKind,
)

__all__ = [
    # canonical serialization
    "assert_canonical_data",
    "canonical_json_bytes",
    "content_hash",
    "to_payload",
    "from_payload",
    "schema_id_of",
    "contract_field_names",
    "CONTRACT_SCHEMAS",
    "CONTRACTS_VERSION",
    "SCHEMA_ALIAS",
    "SCHEMA_APPLICABILITY",
    "SCHEMA_FORM_FIELD",
    "SCHEMA_FORM_OPTION",
    "SCHEMA_FORMSPEC",
    "SCHEMA_OPERATION_EVIDENCE",
    "SCHEMA_PACKAGE",
    "SCHEMA_PRIMITIVE",
    "SCHEMA_RESOLVED_PRIMITIVE",
    "SCHEMA_REVIEW_METADATA",
    "SCHEMA_RULE",
    "SCHEMA_SNAPSHOT",
    "SCHEMA_SOURCE_REF",
    "SCHEMA_VERSION",
    # errors
    "CanonicalizationError",
    "ContractValidationError",
    "LifecycleViolation",
    "SchemaVersionError",
    # vocabularies
    "AliasKind",
    "ALLOWED_LIFECYCLE_TRANSITIONS",
    "Authority",
    "DEFAULT_EXECUTION_MODE",
    "EXECUTABLE_AUTHORITIES",
    "ExecutionMode",
    "KIND_ALLOWED_AUTHORITIES",
    "LifecycleStatus",
    "PrimitiveKind",
    "ReviewDecision",
    "RiskLevel",
    "RULE_BEARING_KINDS",
    "SourceKind",
    # records
    "Applicability",
    "HarnessAlias",
    "HarnessPackage",
    "HarnessPrimitive",
    "HarnessSnapshot",
    "HarnessVersion",
    "ResolvedPrimitive",
    "ReviewMetadata",
    "SourceRef",
    # rules
    "MAX_AST_DEPTH",
    "MAX_AST_NODES",
    "MissingInputPolicy",
    "Rule",
    "RULE_OPERATORS",
    "RuleOperator",
    "RuleSeverity",
    "validate_rule_condition",
    # forms
    "FORBIDDEN_PRESENTATION_KEYS",
    "FormField",
    "FormOption",
    "FormSpec",
    "FormWidget",
    "VALUE_TYPES",
    # evidence
    "EVIDENCE_SECTIONS",
    "EvidenceOutcome",
    "OperationEvidence",
    # authoring separation
    "AUTHORING_ONLY_FIELDS",
]
