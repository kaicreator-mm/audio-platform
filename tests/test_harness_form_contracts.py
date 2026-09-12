"""P0-02 contract freeze: FormSpec allowlist and injection guards.

The widget vocabulary is the exact PRD 18.2 allowlist; the deterministic React
renderer (P0-10) implements exactly these. The server is the authoritative
validator (P0-07); the contract makes executable/networked content
structurally inexpressible. Changing any assertion here is a contract version
bump (ADR-0033).
"""

from __future__ import annotations

import pytest
from audio_harness import contracts as hc

UTC_STAMP = "2026-09-11T12:00:00+00:00"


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


# ------------------------------------------------------------- vocabulary


def test_widget_allowlist_is_frozen_to_the_prd_list() -> None:
    assert {w.value for w in hc.FormWidget} == {
        "single_select",
        "multi_select",
        "toggle",
        "number",
        "range",
        "tag_picker",
        "asset_picker",
        "version_picker",
        "reference_picker",
        "waveform_region",
        "comparison",
        "decision_table",
        "text_short",
        "explanation",
        "risk_notice",
    }


def test_unknown_widget_is_rejected() -> None:
    with pytest.raises(hc.ContractValidationError, match="form widget"):
        a_field(widget="rich_text_editor")
    with pytest.raises(hc.ContractValidationError, match="form widget"):
        a_field(widget="iframe")


def test_widget_allowlist_has_no_code_bearing_component() -> None:
    names = " ".join(hc.FormWidget)
    for word in ("html", "script", "iframe", "code", "custom", "raw"):
        assert word not in names


# ---------------------------------------------------- server-authoritative


def test_value_schema_must_declare_a_known_value_type() -> None:
    with pytest.raises(hc.ContractValidationError, match="value_schema.type"):
        a_field(value_schema={"type": "object"})
    with pytest.raises(hc.ContractValidationError, match="value_schema.type"):
        a_field(value_schema={"enum": [1, 2, 3]})
    with pytest.raises(hc.ContractValidationError, match="value_schema"):
        a_field(value_schema="string")


def test_options_are_confined_to_option_widgets() -> None:
    with pytest.raises(hc.ContractValidationError, match="options"):
        a_field(widget=hc.FormWidget.NUMBER, options=(hc.FormOption(value="1", label="one"),))


def test_presentation_is_inert_snake_case_scalars() -> None:
    field = a_field(presentation={"placeholder": "pick one", "max_choices": 2})
    assert field.presentation == {"placeholder": "pick one", "max_choices": 2}


def test_presentation_cannot_carry_code_or_handlers() -> None:
    for bad_key in ("onclick", "onchange", "html", "script", "href", "src", "template"):
        with pytest.raises(hc.ContractValidationError, match="forbidden"):
            a_field(presentation={bad_key: "x"})
    with pytest.raises(hc.ContractValidationError, match="snake_case"):
        a_field(presentation={"Padding Top": 4})
    with pytest.raises(hc.ContractValidationError, match="scalars"):
        a_field(presentation={"items": [{"label": "nested"}]})


# ---------------------------------------------------------------- FormSpec


def test_formspec_roundtrip_and_schema_identity() -> None:
    spec = a_formspec()
    payload = hc.to_payload(spec)
    assert payload["schema"] == hc.SCHEMA_FORMSPEC
    rebuilt = hc.from_payload(hc.FormSpec, payload)
    assert rebuilt == spec
    assert hc.canonical_json_bytes(hc.to_payload(rebuilt)) == hc.canonical_json_bytes(payload)


def test_formspec_rejects_duplicate_or_missing_fields() -> None:
    with pytest.raises(hc.ContractValidationError, match="duplicate field_id"):
        a_formspec(fields=(a_field(), a_field()))
    with pytest.raises(hc.ContractValidationError, match="at least one field"):
        a_formspec(fields=())


def test_formspec_payload_cannot_smuggle_unknown_keys() -> None:
    payload = hc.to_payload(a_formspec())
    assert set(payload) == {"schema", "formspec_id", "title", "description", "fields"}
    injected = {**payload, "renderer": "javascript:alert(1)"}
    with pytest.raises(hc.ContractValidationError, match="unknown payload field"):
        hc.from_payload(hc.FormSpec, injected)


def test_formspec_schema_is_generated_and_closed() -> None:
    schema = hc.CONTRACT_SCHEMAS["formspec"]
    assert schema["$id"] == "https://audio-platform.dev/schemas/harness/formspec/v1.json"
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {
        "schema",
        "formspec_id",
        "title",
        "description",
        "fields",
    }
    assert "2020-12" in hc.CONTRACT_SCHEMAS["form-field"]["$schema"]
