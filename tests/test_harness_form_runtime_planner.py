"""P0-07: the planner boundary — LLM output may only BE constrained FormSpec
data.

The planner port keeps AI Runtime (P0-08) behind an explicit interface; every
planner response is size-guarded, contract-decoded, deep-validated and then
bound into a PlannedForm (or replaced by the deterministic fallback form).
Recommended values / alternatives / reason / risk / evidence references are
first-class payload fields (PRD 18.4).
"""

from __future__ import annotations

from typing import Any

import pytest
from audio_harness import contracts as hc
from audio_harness.validation import (
    DEFAULT_LIMITS,
    FallbackFormPlanner,
    FormPlannerRequest,
    GuardLimits,
    GuardViolation,
    PlannerOutputError,
    PlannerResponse,
    plan_or_fallback,
    validate_planner_response,
)


def a_field(**overrides: object) -> hc.FormField:
    fields: dict[str, object] = {
        "field_id": "processing_intensity",
        "widget": hc.FormWidget.SINGLE_SELECT,
        "label": "Processing intensity",
        "value_schema": {"type": "string", "enum": ["conservative", "balanced", "aggressive"]},
        "options": (
            hc.FormOption(value="conservative", label="Conservative"),
            hc.FormOption(value="balanced", label="Balanced"),
            hc.FormOption(value="aggressive", label="Aggressive"),
        ),
    }
    fields.update(overrides)
    return hc.FormField(**fields)  # type: ignore[arg-type]


def a_formspec(**overrides: object) -> hc.FormSpec:
    fields: dict[str, object] = {
        "formspec_id": "audio.vocal-production.form.intensity",
        "title": "Vocal processing intensity",
        "description": "Choose how hard the vocal chain should work.",
        "fields": (a_field(),),
    }
    fields.update(overrides)
    return hc.FormSpec(**fields)  # type: ignore[arg-type]


def a_request(**overrides: object) -> FormPlannerRequest:
    fields: dict[str, object] = {
        "request_id": "op-2026-09-11-0001",
        "goal": "Process the lead vocal for release",
        "audio_context": {"genre": "ballad", "loudness_lufs": -18.5, "stems_ready": True},
        "harness_snapshot_id": "hsnap-0f61ea2c5b3d4e7a",
        "workflow": "vocal-production",
        "decision_model": "vocal-chain.default",
        "existing_rule_ids": ("audio.delivery.rule.true-peak",),
        "project_preferences": ("natural_transients",),
        "historical_decisions": ("chose conservative intensity on 2026-08-01",),
    }
    fields.update(overrides)
    return FormPlannerRequest(**fields)  # type: ignore[arg-type]


def a_response(**overrides: object) -> PlannerResponse:
    fields: dict[str, object] = {
        "planner_id": "fake.planner/v1",
        "formspec": hc.to_payload(a_formspec()),
        "recommended_values": {"processing_intensity": "balanced"},
        "alternatives": {"processing_intensity": ("conservative", "aggressive")},
        "reason": "Ballad material usually tolerates a balanced chain best.",
        "risk": "Aggressive settings may dull consonants.",
        "missing_information": ("reference track loudness",),
        "validation_requirements": ("true-peak <= -1 dBTP",),
        "evidence_refs": ("cairn:assertion/42@v3",),
    }
    fields.update(overrides)
    return PlannerResponse(**fields)  # type: ignore[arg-type]


class ScriptedPlanner:
    """Fake adapter: returns a canned response or raises."""

    def __init__(
        self, response: PlannerResponse | None = None, error: Exception | None = None
    ) -> None:
        self._response = response
        self._error = error
        self.calls: list[FormPlannerRequest] = []

    def plan(self, request: FormPlannerRequest) -> PlannerResponse:
        self.calls.append(request)
        if self._error is not None:
            raise self._error
        assert self._response is not None
        return self._response


# ------------------------------------------------------------ planner input


def test_request_rejects_empty_goal_and_non_canonical_context() -> None:
    with pytest.raises(hc.ContractValidationError, match="goal"):
        a_request(goal="   ")
    with pytest.raises(hc.CanonicalizationError):
        a_request(audio_context={"bad": object()})  # type: ignore[dict-item]


def test_request_carries_the_prd_18_3_planner_inputs() -> None:
    request = a_request()
    assert request.goal == "Process the lead vocal for release"
    assert request.harness_snapshot_id == "hsnap-0f61ea2c5b3d4e7a"
    assert request.existing_rule_ids == ("audio.delivery.rule.true-peak",)


# ----------------------------------------------------------- planner output


def test_valid_response_binds_into_a_validated_planned_form() -> None:
    planned = validate_planner_response(a_response(), request=a_request())
    assert isinstance(planned.formspec, hc.FormSpec)
    assert planned.source == "planner"
    assert planned.recommended_values == {"processing_intensity": "balanced"}
    assert planned.alternatives == {"processing_intensity": ("conservative", "aggressive")}
    assert planned.reason.startswith("Ballad")
    assert planned.risk.startswith("Aggressive")
    assert planned.missing_information == ("reference track loudness",)
    assert planned.validation_requirements == ("true-peak <= -1 dBTP",)
    assert planned.evidence_refs == ("cairn:assertion/42@v3",)
    assert len(planned.content_hash) == 64


def test_recommended_values_and_alternatives_are_schema_checked() -> None:
    with pytest.raises(PlannerOutputError, match="unknown_field"):
        validate_planner_response(
            a_response(recommended_values={"unknown_field": "balanced"}), request=a_request()
        )
    with pytest.raises(PlannerOutputError, match="processing_intensity"):
        validate_planner_response(
            a_response(recommended_values={"processing_intensity": "yeet"}), request=a_request()
        )
    with pytest.raises(PlannerOutputError, match="alternatives"):
        validate_planner_response(
            a_response(alternatives={"processing_intensity": ("conservative", "nope")}),
            request=a_request(),
        )
    with pytest.raises(PlannerOutputError, match="processing_intensity"):
        validate_planner_response(
            a_response(recommended_values={"processing_intensity": None}), request=a_request()
        )


def test_planner_cannot_inject_widgets_markup_or_extra_payload_keys() -> None:
    widget_attack = hc.to_payload(a_formspec())
    widget_attack["fields"][0]["widget"] = "iframe"
    with pytest.raises(PlannerOutputError, match="iframe"):
        validate_planner_response(a_response(formspec=widget_attack), request=a_request())
    presentation_attack = hc.to_payload(a_formspec())
    presentation_attack["fields"][0]["presentation"] = {"onclick": "alert(1)"}
    with pytest.raises(PlannerOutputError, match="forbidden"):
        validate_planner_response(a_response(formspec=presentation_attack), request=a_request())
    smuggled: dict[str, Any] = hc.to_payload(a_formspec())
    smuggled["renderer"] = "<script>alert(1)</script>"
    with pytest.raises(PlannerOutputError, match="unknown payload field"):
        validate_planner_response(a_response(formspec=smuggled), request=a_request())


def test_planner_garbage_is_rejected_not_interpreted() -> None:
    with pytest.raises(PlannerOutputError, match="mapping"):
        validate_planner_response(a_response(formspec="<html>404</html>"), request=a_request())
    with pytest.raises(PlannerOutputError, match="malformed"):
        broken = hc.to_payload(a_formspec())
        broken["fields"] = []
        validate_planner_response(a_response(formspec=broken), request=a_request())


def test_planner_response_is_size_guarded() -> None:
    with pytest.raises(GuardViolation, match="max_payload_bytes"):
        validate_planner_response(
            a_response(), request=a_request(), limits=GuardLimits(max_payload_bytes=32)
        )


# ------------------------------------------------------ deterministic fallback


def test_fallback_planner_produces_a_valid_deterministic_form() -> None:
    first = validate_planner_response(
        FallbackFormPlanner().plan(a_request()), request=a_request(), source="fallback"
    )
    second = validate_planner_response(
        FallbackFormPlanner().plan(a_request()), request=a_request(), source="fallback"
    )
    assert first.formspec == second.formspec
    assert first.content_hash == second.content_hash  # deterministic, no clock/randomness
    other = validate_planner_response(
        FallbackFormPlanner().plan(a_request(goal="Master the chorus")),
        request=a_request(),
        source="fallback",
    )
    assert other.content_hash != first.content_hash  # but still request-derived
    assert other.formspec.fields  # never empty


def test_plan_or_fallback_survives_a_raising_planner() -> None:
    planner = ScriptedPlanner(error=RuntimeError("ai runtime offline"))
    planned = plan_or_fallback(planner, a_request())
    assert planned.source == "fallback"
    assert "ai runtime offline" in (planned.fallback_reason or "")
    assert planned.formspec.formspec_id  # usable form
    assert planner.calls == [planner.calls[0]]  # the attempt happened exactly once


def test_plan_or_fallback_survives_an_invalid_planner_response() -> None:
    planner = ScriptedPlanner(response=a_response(formspec={"schema": "apx.harness.formspec/v1"}))
    planned = plan_or_fallback(planner, a_request())
    assert planned.source == "fallback"
    assert planned.recommended_values  # fallback carries its own recommendation
    assert planned.fallback_reason


def test_plan_or_fallback_passes_a_valid_plan_through() -> None:
    planner = ScriptedPlanner(response=a_response())
    planned = plan_or_fallback(planner, a_request())
    assert planned.source == "planner"
    assert planned.fallback_reason == ""
    assert planned.formspec == a_formspec()


def test_fallback_form_is_submit_ready() -> None:
    from audio_harness.validation import FormSubmission, InMemoryIdempotencyStore, submit_form

    planned = plan_or_fallback(ScriptedPlanner(error=RuntimeError("down")), a_request())
    store: InMemoryIdempotencyStore = InMemoryIdempotencyStore()
    receipt = submit_form(
        store,
        planned.formspec,
        FormSubmission(
            submission_id="sub-fallback-1",
            formspec_id=planned.formspec.formspec_id,
            values={
                **planned.recommended_values,
                "goal_confirmation": "Process the lead vocal for release",
            },
        ),
        limits=DEFAULT_LIMITS,
    )
    assert receipt.accepted
