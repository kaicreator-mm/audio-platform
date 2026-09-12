"""The planner boundary: an LLM may only PRODUCE constrained FormSpec data.

PRD 18: the LLM never ships React/HTML/JS. This module owns the explicit port
(``FormPlannerPort``), the request/response DTOs (PRD 18.3/18.4 -- recommended
values, alternatives, reason, risk, missing information, validation
requirements and evidence references are FIRST-CLASS payload fields), the
validate-before-use gate, and the deterministic fallback form used when the
planner fails or lies.

Flow (execution rule: "planner output is schema-validated before it is
persisted or returned")::

    planner.plan(request) -> PlannerResponse (raw, untrusted)
        -> guards (size/depth/text)          -- raises GuardViolation
        -> contract decode (from_payload)    -- raises Contract*Error
        -> deep coherence validation         -- raises FormSpecInvalid
        -> recommendation/alternative checks -- raises PlannerOutputError
        -> PlannedForm (frozen, hashed, ready for P0-09/P0-10)

Any planner failure (exception OR invalid output) degrades to the
deterministic fallback form; the server never crashes and never renders
unvalidated planner data. The AI Runtime port (P0-08) plugs in BEHIND
``FormPlannerPort`` -- guessing its API here is explicitly forbidden.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Protocol, runtime_checkable

from ..contracts import (
    CanonicalizationError,
    ContractValidationError,
    FormField,
    FormOption,
    FormSpec,
    FormWidget,
    SchemaVersionError,
    assert_canonical_data,
    content_hash,
    to_payload,
)
from .errors import FormSpecInvalid, PlannerOutputError, SchemaUnsupportedError
from .formspec_validator import DISPLAY_WIDGETS, validate_formspec_payload
from .guards import DEFAULT_LIMITS, GuardLimits, check_text, scan_payload
from .json_schema import validate_value

__all__ = [
    "FALLBACK_FORMSPEC_ID",
    "FallbackFormPlanner",
    "FormPlannerPort",
    "FormPlannerRequest",
    "PlannedForm",
    "PlannerResponse",
    "fallback_formspec",
    "plan_or_fallback",
    "validate_planner_response",
]

FALLBACK_FORMSPEC_ID = "form.fallback.confirm-goal"


def _require_text(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{what} must be a non-empty string")
    return value


def _require_text_tuple(values: object, what: str) -> tuple[str, ...]:
    if isinstance(values, (list, tuple)) and all(isinstance(v, str) for v in values):
        return tuple(values)
    raise ContractValidationError(f"{what} must be a sequence of strings")


# --------------------------------------------------------------- planner input


@dataclass(frozen=True)
class FormPlannerRequest:
    """What a planner may look at (PRD 18.3). Small, canonical, no secrets."""

    request_id: str
    goal: str
    audio_context: Mapping[str, object] = field(default_factory=dict)
    harness_snapshot_id: str = ""
    workflow: str = ""
    decision_model: str = ""
    existing_rule_ids: tuple[str, ...] = ()
    project_preferences: tuple[str, ...] = ()
    historical_decisions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_text(self.request_id, "request_id")
        _require_text(self.goal, "goal")
        for what in ("harness_snapshot_id", "workflow", "decision_model"):
            if not isinstance(getattr(self, what), str):
                raise ContractValidationError(f"{what} must be a string")
        for what in ("existing_rule_ids", "project_preferences", "historical_decisions"):
            _require_text_tuple(getattr(self, what), what)
        if not isinstance(self.audio_context, Mapping):
            raise ContractValidationError("audio_context must be a mapping")
        assert_canonical_data(self.audio_context, "audio_context")


# -------------------------------------------------------------- planner output


@dataclass(frozen=True)
class PlannerResponse:
    """Raw, UNVALIDATED planner output (PRD 18.4). Never render it directly."""

    planner_id: str
    formspec: Mapping[str, object]
    recommended_values: Mapping[str, object] = field(default_factory=dict)
    alternatives: Mapping[str, tuple[object, ...]] = field(default_factory=dict)
    reason: str = ""
    risk: str = ""
    missing_information: tuple[str, ...] = ()
    validation_requirements: tuple[str, ...] = ()
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_text(self.planner_id, "planner_id")
        # formspec is deliberately UNCHECKED here: adapters may construct this
        # DTO from arbitrary planner bytes; validate_planner_response rejects
        # everything that is not a valid constrained FormSpec payload.
        if not isinstance(self.recommended_values, Mapping):
            raise ContractValidationError("recommended_values must be a mapping")
        if not isinstance(self.alternatives, Mapping):
            raise ContractValidationError("alternatives must be a mapping")
        object.__setattr__(
            self,
            "alternatives",
            {key: tuple(values) for key, values in self.alternatives.items()},
        )
        for what in ("missing_information", "validation_requirements", "evidence_refs"):
            object.__setattr__(self, what, _require_text_tuple(getattr(self, what), what))


@dataclass(frozen=True)
class PlannedForm:
    """Validated planner output bound to its request. Safe to persist/return."""

    formspec: FormSpec
    source: str  # "planner" | "fallback"
    recommended_values: Mapping[str, object]
    alternatives: Mapping[str, tuple[object, ...]]
    reason: str
    risk: str
    missing_information: tuple[str, ...]
    validation_requirements: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    content_hash: str
    fallback_reason: str = ""


@runtime_checkable
class FormPlannerPort(Protocol):
    """Explicit port; the AI Runtime adapter (P0-08) plugs in behind this."""

    def plan(self: FormPlannerPort, request: FormPlannerRequest) -> PlannerResponse: ...


# ------------------------------------------------------------- validate gate


def _check_suggested_value(
    fields: Mapping[str, FormField],
    field_id: str,
    value: object,
    what: str,
    limits: GuardLimits,
) -> None:
    """A recommended value or alternative must satisfy the field's own schema."""
    target = fields.get(field_id)
    if target is None:
        raise PlannerOutputError(f"{what}.{field_id}: unknown field_id for the planned FormSpec")
    if target.widget in DISPLAY_WIDGETS:
        raise PlannerOutputError(f"{what}.{field_id}: display-only widgets take no suggested value")
    if value is None:
        raise PlannerOutputError(f"{what}.{field_id}: null is not a form value")
    scan_payload({field_id: value}, what=f"{what}.{field_id}", limits=limits)
    issues = validate_value(value, target.value_schema, path=f"$.{field_id}", limits=limits)
    if issues:
        raise PlannerOutputError(f"{what}: " + "; ".join(str(issue) for issue in issues))


def validate_planner_response(
    response: PlannerResponse,
    *,
    request: FormPlannerRequest,
    limits: GuardLimits = DEFAULT_LIMITS,
    source: str = "planner",
) -> PlannedForm:
    """Guard, decode and deep-validate planner output; bind it to the request.

    Raises ``GuardViolation`` for oversize payloads and ``PlannerOutputError``
    for anything that is not a valid constrained FormSpec with schema-checked
    recommendations. The returned ``PlannedForm`` is the ONLY shape that may
    travel onward (persisted by P0-03/P0-09, rendered by P0-10).
    """
    if not isinstance(response.formspec, Mapping):
        raise PlannerOutputError(
            f"planner formspec must be a JSON mapping, got {type(response.formspec).__name__}"
        )
    scan_payload(dict(response.formspec), what="planner formspec", limits=limits)
    scan_payload(dict(response.recommended_values), what="planner recommended", limits=limits)
    scan_payload(dict(response.alternatives), what="planner alternatives", limits=limits)
    for what, text in (("reason", response.reason), ("risk", response.risk)):
        if not isinstance(text, str):
            raise PlannerOutputError(f"{what} must be a string")
        check_text(text, f"$.{what}", limits)
    for what in ("missing_information", "validation_requirements", "evidence_refs"):
        for entry in getattr(response, what):
            check_text(entry, f"$.{what}[]", limits)

    try:
        spec = validate_formspec_payload(dict(response.formspec), limits=limits)
    except (
        ContractValidationError,
        SchemaVersionError,
        CanonicalizationError,
        FormSpecInvalid,
        SchemaUnsupportedError,
    ) as exc:
        # GuardViolation is deliberately NOT caught: size problems stay
        # guard problems and propagate with their own meaning.
        raise PlannerOutputError(f"planner produced a malformed FormSpec: {exc}") from exc

    fields = {form_field.field_id: form_field for form_field in spec.fields}
    recommended = dict(response.recommended_values)
    for field_id, value in recommended.items():
        _check_suggested_value(fields, field_id, value, "recommended_values", limits)
    alternatives = dict(response.alternatives)
    for field_id, values in alternatives.items():
        if not values:
            raise PlannerOutputError(
                f"alternatives.{field_id}: empty alternative set; omit the key instead"
            )
        for value in values:
            _check_suggested_value(fields, field_id, value, "alternatives", limits)

    planned_hash = content_hash(
        {
            "request_id": request.request_id,
            "formspec": to_payload(spec),
            "recommended_values": recommended,
            "alternatives": alternatives,
        }
    )
    return PlannedForm(
        formspec=spec,
        source=source,
        recommended_values=recommended,
        alternatives=alternatives,
        reason=response.reason,
        risk=response.risk,
        missing_information=response.missing_information,
        validation_requirements=response.validation_requirements,
        evidence_refs=response.evidence_refs,
        content_hash=planned_hash,
    )


# --------------------------------------------------- deterministic fallback


def fallback_formspec(request: FormPlannerRequest) -> FormSpec:
    """The deterministic form shown when no planner output is usable.

    Derived ONLY from the request content (no clock, no randomness), so the
    same request always yields the same form. It passes the same deep
    validation as any planner-produced spec.
    """
    goal = request.goal
    return FormSpec(
        formspec_id=FALLBACK_FORMSPEC_ID,
        title="Confirm the processing goal",
        description=(
            "The form planner is unavailable or returned no valid form; "
            "confirm the goal to continue."
        ),
        fields=(
            FormField(
                field_id="goal_confirmation",
                widget=FormWidget.TEXT_SHORT,
                label="Goal to confirm",
                value_schema={"type": "string", "minLength": 1, "maxLength": 500},
                help_text=goal[:280],
                presentation={"placeholder": goal[:120]},
            ),
            FormField(
                field_id="proceed",
                widget=FormWidget.SINGLE_SELECT,
                label="Proceed with this goal?",
                value_schema={"type": "string", "enum": ["confirm", "adjust"]},
                options=(
                    FormOption(value="confirm", label="Confirm"),
                    FormOption(value="adjust", label="Adjust the goal first"),
                ),
            ),
        ),
    )


class FallbackFormPlanner:
    """In-package deterministic planner (fake adapter for the planner port)."""

    planner_id = "fallback.deterministic/v1"

    def plan(self, request: FormPlannerRequest) -> PlannerResponse:
        spec = fallback_formspec(request)
        return PlannerResponse(
            planner_id=self.planner_id,
            formspec=to_payload(spec),
            recommended_values={
                "goal_confirmation": request.goal[:500],
                "proceed": "confirm",
            },
            reason="deterministic fallback: planner unavailable or returned no valid form",
        )


def plan_or_fallback(
    planner: FormPlannerPort,
    request: FormPlannerRequest,
    *,
    limits: GuardLimits = DEFAULT_LIMITS,
) -> PlannedForm:
    """Try the planner; ANY failure degrades to the deterministic fallback.

    The server is the final validator and must never crash on planner input,
    so every exception from ``plan``/validation is absorbed into
    ``PlannedForm.fallback_reason`` (audit/evidence keeps the cause).
    """
    try:
        response = planner.plan(request)
        return validate_planner_response(response, request=request, limits=limits, source="planner")
    except Exception as exc:  # planner output is untrusted by design
        fallback = FallbackFormPlanner().plan(request)
        planned = validate_planner_response(
            fallback, request=request, limits=limits, source="fallback"
        )
        return replace(planned, fallback_reason=f"{type(exc).__name__}: {exc}")
