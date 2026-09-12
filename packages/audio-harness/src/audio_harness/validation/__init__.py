"""``audio_harness.validation`` -- the P0-07 structured form backend runtime.

Server-authoritative FormSpec validation, a closed draft-2020-12 JSON Schema
subset, size/depth/sanitize guards, the planner boundary (LLM output may only
BE constrained FormSpec data) with a deterministic fallback form, and
idempotency-aware submission handling. Layered ON TOP of the frozen
``audio_harness.contracts`` surface -- nothing here loosens the contract.

Framework-neutral: no third-party imports (ADR-0033, ``dependencies = []``).
HTTP wiring belongs to the app layer (P0-09); this package stays pure.
"""

from __future__ import annotations

from .errors import (
    FormRuntimeError,
    FormSpecInvalid,
    GuardViolation,
    IdempotencyConflict,
    Issue,
    PlannerOutputError,
    SchemaUnsupportedError,
    SubmissionRejected,
)
from .formspec_validator import (
    DISPLAY_WIDGETS,
    OPTION_WIDGETS,
    validate_formspec,
    validate_formspec_payload,
)
from .guards import DEFAULT_LIMITS, GuardLimits, check_text, scan_payload
from .json_schema import SUPPORTED_SCHEMA_KEYWORDS, check_schema, validate_value
from .planner import (
    FALLBACK_FORMSPEC_ID,
    FallbackFormPlanner,
    FormPlannerPort,
    FormPlannerRequest,
    PlannedForm,
    PlannerResponse,
    fallback_formspec,
    plan_or_fallback,
    validate_planner_response,
)
from .submission import (
    FormSubmission,
    IdempotencyStore,
    InMemoryIdempotencyStore,
    SubmissionReceipt,
    submit_form,
    validate_submission,
)

__all__ = [
    # errors
    "FormRuntimeError",
    "FormSpecInvalid",
    "GuardViolation",
    "IdempotencyConflict",
    "Issue",
    "PlannerOutputError",
    "SchemaUnsupportedError",
    "SubmissionRejected",
    # guards
    "DEFAULT_LIMITS",
    "GuardLimits",
    "check_text",
    "scan_payload",
    # json schema subset
    "SUPPORTED_SCHEMA_KEYWORDS",
    "check_schema",
    "validate_value",
    # formspec deep validation
    "DISPLAY_WIDGETS",
    "OPTION_WIDGETS",
    "validate_formspec",
    "validate_formspec_payload",
    # planner boundary
    "FALLBACK_FORMSPEC_ID",
    "FallbackFormPlanner",
    "FormPlannerPort",
    "FormPlannerRequest",
    "PlannedForm",
    "PlannerResponse",
    "fallback_formspec",
    "plan_or_fallback",
    "validate_planner_response",
    # submission / idempotency
    "FormSubmission",
    "IdempotencyStore",
    "InMemoryIdempotencyStore",
    "SubmissionReceipt",
    "submit_form",
    "validate_submission",
]
