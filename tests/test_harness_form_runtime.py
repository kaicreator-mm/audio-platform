"""P0-07: FormSpec runtime validation, guards, submission and idempotency.

Layered ON TOP of the frozen P0-02 contract (never replacing it): the server
is the authoritative validator, guards bound hostile payloads, and submissions
are idempotency-aware. Widget coherence rules here are runtime policy; the
frozen contract surface is exercised but never modified.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from audio_harness import contracts as hc
from audio_harness.validation import (
    DEFAULT_LIMITS,
    SUPPORTED_SCHEMA_KEYWORDS,
    FormSpecInvalid,
    FormSubmission,
    GuardLimits,
    GuardViolation,
    IdempotencyConflict,
    InMemoryIdempotencyStore,
    Issue,
    SchemaUnsupportedError,
    SubmissionReceipt,
    SubmissionRejected,
    check_schema,
    check_text,
    scan_payload,
    submit_form,
    validate_formspec,
    validate_formspec_payload,
    validate_submission,
    validate_value,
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
        "fields": (
            a_field(),
            a_field(
                field_id="loudness_target",
                widget=hc.FormWidget.NUMBER,
                label="Target loudness (LUFS)",
                value_schema={"type": "number", "minimum": -30, "maximum": 0},
                options=(),
                required=False,
            ),
            a_field(
                field_id="use_de_esser",
                widget=hc.FormWidget.TOGGLE,
                label="De-esser",
                value_schema={"type": "boolean"},
                options=(),
            ),
            a_field(
                field_id="notes",
                widget=hc.FormWidget.TEXT_SHORT,
                label="Supplemental notes",
                value_schema={"type": "string", "maxLength": 200},
                options=(),
                required=False,
            ),
        ),
    }
    fields.update(overrides)
    return hc.FormSpec(**fields)  # type: ignore[arg-type]


VALID_VALUES: dict[str, object] = {
    "processing_intensity": "balanced",
    "loudness_target": -14.0,
    "use_de_esser": True,
    "notes": "tame the sibilance first",
}


def a_submission(**overrides: object) -> FormSubmission:
    fields: dict[str, object] = {
        "submission_id": "sub-0001",
        "formspec_id": "audio.vocal-production.form.intensity",
        "values": dict(VALID_VALUES),
        "submitted_by": "engineer",
    }
    fields.update(overrides)
    return FormSubmission(**fields)  # type: ignore[arg-type]


# ------------------------------------------------------------------- guards


def test_guard_limit_defaults_are_stable_product_constants() -> None:
    assert DEFAULT_LIMITS.max_depth == 16  # aligned with MAX_AST_DEPTH budgeting
    assert DEFAULT_LIMITS.max_fields == 64
    assert DEFAULT_LIMITS.max_options_per_field == 64
    assert DEFAULT_LIMITS.max_payload_bytes > 0
    assert DEFAULT_LIMITS.max_string_length > 0
    assert DEFAULT_LIMITS.max_values > 0


def test_scan_payload_returns_canonical_byte_size() -> None:
    size = scan_payload({"b": 1, "a": [True, None, "x"]}, what="test", limits=DEFAULT_LIMITS)
    assert size == len(b'{"a":[true,null,"x"],"b":1}')


def test_scan_payload_rejects_oversize_depth_and_text() -> None:
    with pytest.raises(GuardViolation, match="max_payload_bytes"):
        scan_payload(["a", "b"], what="test", limits=GuardLimits(max_payload_bytes=4))
    with pytest.raises(GuardViolation, match="depth"):
        scan_payload({"a": {"b": {"c": 1}}}, what="test", limits=GuardLimits(max_depth=2))
    with pytest.raises(GuardViolation, match="max_string_length"):
        scan_payload(["toolooooooooong"], what="test", limits=GuardLimits(max_string_length=4))
    with pytest.raises(GuardViolation, match="max_values"):
        scan_payload([1, 2, 3, 4], what="test", limits=GuardLimits(max_values=3))


def test_scan_payload_rejects_non_json_like_contracts() -> None:
    with pytest.raises(hc.CanonicalizationError):
        scan_payload({"bad": {1, 2}}, what="test", limits=DEFAULT_LIMITS)
    with pytest.raises(hc.CanonicalizationError):
        scan_payload(Decimal("1.5"), what="test", limits=DEFAULT_LIMITS)


def test_check_text_rejects_control_characters_and_lone_surrogates() -> None:
    check_text("line\nbreak\ttab", "$.ok", DEFAULT_LIMITS)  # accepted
    for bad in ("null\x00byte", "\x1fescape", "\x7fdel", "\u009fc1", "lone\ud800surrogate"):
        with pytest.raises(GuardViolation):
            check_text(bad, "$.bad", DEFAULT_LIMITS)


# ------------------------------------------------------ JSON Schema subset


def test_json_schema_subset_is_closed_and_documented() -> None:
    assert {"type", "enum", "const", "items", "uniqueItems"} <= set(SUPPORTED_SCHEMA_KEYWORDS)
    for forbidden in ("$ref", "anyOf", "oneOf", "allOf", "not", "prefixItems", "$schema"):
        assert forbidden not in SUPPORTED_SCHEMA_KEYWORDS


def test_validate_value_accepts_the_documented_subset() -> None:
    assert validate_value("balanced", {"type": "string", "enum": ["balanced"]}) == ()
    assert validate_value(3, {"type": "integer", "minimum": 1, "maximum": 5}) == ()
    assert validate_value(-14.0, {"type": "number"}) == ()
    assert validate_value(True, {"type": "boolean"}) == ()
    assert validate_value(["a", "b"], {"type": "array", "items": {"type": "string"}}) == ()
    assert validate_value("x", {"const": "x"}) == ()


def test_validate_value_bool_is_never_a_number_or_integer() -> None:
    # python-jsonschema pins this: bool inheriting from int must not leak through.
    assert validate_value(True, {"type": "integer"})
    assert validate_value(True, {"type": "number"})


def test_validate_value_follows_draft_2020_12_semantics() -> None:
    assert validate_value(2.0, {"type": "integer"}) == ()  # zero fractional part
    assert validate_value(1, {"type": "string"})
    assert validate_value("abc", {"pattern": "b+"}) == ()  # search, not fullmatch
    assert validate_value("abc", {"pattern": "^z+$"})
    assert validate_value(0.0, {"type": "number", "exclusiveMinimum": 0})
    assert validate_value(float("nan"), {"type": "number"})
    assert validate_value([1, 1], {"type": "array", "uniqueItems": True})
    assert validate_value([True, 1], {"type": "array", "uniqueItems": True}) == ()
    assert validate_value(7, {"type": "integer", "multipleOf": 3})


def test_validate_value_reports_every_issue_with_json_paths() -> None:
    issues = validate_value(
        {"no": "objects"},
        {"type": "array", "items": {"type": "string", "minLength": 2}},
        path="$.picks",
    )
    assert issues  # a mapping is not an array -> exactly one type issue
    assert issues[0].path == "$.picks"
    array_issues = validate_value(
        ["ok", "x"], {"type": "array", "items": {"type": "string", "minLength": 2}}, path="$.picks"
    )
    assert [i.path for i in array_issues] == ["$.picks[1]"]


def test_validate_value_enum_equality_is_canonical() -> None:
    assert validate_value(True, {"enum": [1, 2]})  # bool never equals 1
    assert validate_value(1, {"enum": [1, 2]}) == ()


def test_check_schema_fails_closed_on_unsupported_or_malformed_keywords() -> None:
    for bad in (
        {"type": "string", "anyOf": []},
        {"type": "string", "$ref": "#/x"},
        {"type": "object"},
        {"enum": []},
        {"type": "string", "minLength": -1},
        {"type": "number", "multipleOf": 0},
        {"type": "string", "pattern": "("},  # invalid regex
        {"type": "string", "minimum": "1"},  # wrong-typed constraint
    ):
        with pytest.raises((SchemaUnsupportedError, GuardViolation)):
            check_schema(bad, path="$")


def test_check_schema_enforces_a_depth_budget() -> None:
    deep: dict[str, object] = {"type": "array"}
    node = deep
    for _ in range(6):
        node["items"] = {"type": "array"}
        node = node["items"]  # type: ignore[assignment]
    with pytest.raises(GuardViolation, match="depth"):
        check_schema(deep, path="$", limits=GuardLimits(max_depth=3))


# ---------------------------------------------------- FormSpec deep checks


def test_validate_formspec_accepts_a_coherent_spec() -> None:
    validate_formspec(a_formspec(), limits=DEFAULT_LIMITS)


def test_validate_formspec_requires_options_on_option_widgets() -> None:
    with pytest.raises(FormSpecInvalid, match="processing_intensity"):
        validate_formspec(a_formspec(fields=(a_field(options=()),)), limits=DEFAULT_LIMITS)


def test_validate_formspec_pins_enum_to_option_values() -> None:
    with pytest.raises(FormSpecInvalid, match="enum"):
        validate_formspec(
            a_formspec(
                fields=(
                    a_field(value_schema={"type": "string", "enum": ["conservative", "other"]}),
                )
            ),
            limits=DEFAULT_LIMITS,
        )


def test_validate_formspec_rejects_duplicate_option_values() -> None:
    dup = a_field(
        options=(
            hc.FormOption(value="balanced", label="Balanced"),
            hc.FormOption(value="balanced", label="Balanced again"),
        )
    )
    with pytest.raises(FormSpecInvalid, match="duplicate"):
        validate_formspec(a_formspec(fields=(dup,)), limits=DEFAULT_LIMITS)


@pytest.mark.parametrize(
    ("widget", "schema"),
    [
        (hc.FormWidget.MULTI_SELECT, {"type": "array"}),
        (hc.FormWidget.MULTI_SELECT, {"type": "array", "items": {"type": "string"}}),
        (hc.FormWidget.MULTI_SELECT, {"type": "string", "enum": ["a"]}),
    ],
    ids=["no-items", "items-without-enum", "not-array"],
)
def test_validate_formspec_multi_select_items_must_enumerate_options(
    widget: hc.FormWidget, schema: dict[str, object]
) -> None:
    field = a_field(
        field_id="picks",
        widget=widget,
        value_schema=schema,
        options=(
            hc.FormOption(value="a", label="A"),
            hc.FormOption(value="b", label="B"),
        ),
    )
    with pytest.raises(FormSpecInvalid, match="picks"):
        validate_formspec(a_formspec(fields=(field,)), limits=DEFAULT_LIMITS)


def test_validate_formspec_widget_value_types_are_pinned() -> None:
    cases = [
        (
            a_field(
                field_id="t",
                widget=hc.FormWidget.TOGGLE,
                options=(),
                value_schema={"type": "string"},
            ),
            "t",
        ),
        (
            a_field(
                field_id="r",
                widget=hc.FormWidget.RANGE,
                options=(),
                value_schema={"type": "number"},
            ),
            "r",
        ),  # range needs bounds
        (
            a_field(
                field_id="g",
                widget=hc.FormWidget.TAG_PICKER,
                options=(),
                value_schema={"type": "string"},
            ),
            "g",
        ),
        (
            a_field(
                field_id="w",
                widget=hc.FormWidget.WAVEFORM_REGION,
                options=(),
                value_schema={"type": "string"},
            ),
            "w",
        ),
        (
            a_field(
                field_id="n",
                widget=hc.FormWidget.NUMBER,
                options=(),
                value_schema={"type": "string"},
            ),
            "n",
        ),
    ]
    for field, field_id in cases:
        with pytest.raises(FormSpecInvalid, match=field_id):
            validate_formspec(a_formspec(fields=(field,)), limits=DEFAULT_LIMITS)


def test_validate_formspec_display_widgets_are_optional_and_string_typed() -> None:
    notice = a_field(
        field_id="risk",
        widget=hc.FormWidget.RISK_NOTICE,
        label="Risk",
        value_schema={"type": "string"},
        options=(),
    )  # required defaults to True -> unsatisfiable display field
    with pytest.raises(FormSpecInvalid, match="risk"):
        validate_formspec(a_formspec(fields=(notice,)), limits=DEFAULT_LIMITS)
    optional = a_field(
        field_id="risk2",
        widget=hc.FormWidget.RISK_NOTICE,
        label="Risk",
        value_schema={"type": "string"},
        options=(),
        required=False,
    )
    validate_formspec(a_formspec(fields=(optional,)), limits=DEFAULT_LIMITS)


def test_validate_formspec_surfaces_malformed_value_schemas_as_issues() -> None:
    field = a_field(
        field_id="broken",
        widget=hc.FormWidget.TEXT_SHORT,
        label="Broken",
        value_schema={"type": "string", "anyOf": []},
        options=(),
    )
    with pytest.raises(FormSpecInvalid, match="anyOf"):
        validate_formspec(a_formspec(fields=(field,)), limits=DEFAULT_LIMITS)


def test_validate_formspec_enforces_field_and_option_budgets() -> None:
    tiny = GuardLimits(max_fields=1, max_options_per_field=2)
    with pytest.raises(GuardViolation, match="max_fields"):
        validate_formspec(a_formspec(), limits=tiny)
    fat = a_field(
        options=tuple(hc.FormOption(value=f"o{i}", label=f"O{i}") for i in range(3)),
        value_schema={"type": "string", "enum": [f"o{i}" for i in range(3)]},
    )
    with pytest.raises(GuardViolation, match="max_options_per_field"):
        validate_formspec(a_formspec(fields=(fat,)), limits=tiny)


# ------------------------------------------------ FormSpec payload boundary


def test_validate_formspec_payload_decodes_and_deep_validates() -> None:
    payload = hc.to_payload(a_formspec())
    spec = validate_formspec_payload(payload, limits=DEFAULT_LIMITS)
    assert spec == a_formspec()


def test_payload_boundary_never_lets_unknown_widgets_through() -> None:
    payload = hc.to_payload(a_formspec())
    payload["fields"][0]["widget"] = "iframe"  # raw payload: bypasses the constructor
    with pytest.raises(hc.ContractValidationError, match="iframe"):
        validate_formspec_payload(payload, limits=DEFAULT_LIMITS)


def test_payload_boundary_never_lets_handler_presentation_through() -> None:
    payload = hc.to_payload(a_formspec())
    payload["fields"][0]["presentation"] = {"onclick": "alert(1)"}
    with pytest.raises(hc.ContractValidationError, match="forbidden"):
        validate_formspec_payload(payload, limits=DEFAULT_LIMITS)


def test_payload_boundary_rejects_oversize_and_non_json() -> None:
    with pytest.raises(GuardViolation, match="max_payload_bytes"):
        validate_formspec_payload(
            hc.to_payload(a_formspec()), limits=GuardLimits(max_payload_bytes=16)
        )
    with pytest.raises(hc.CanonicalizationError):
        validate_formspec_payload({"schema": hc.SCHEMA_FORMSPEC, "x": {1}}, limits=DEFAULT_LIMITS)


# ---------------------------------------------------- submission validation


def test_valid_submission_normalizes_values() -> None:
    normalized = validate_submission(a_formspec(), a_submission(), limits=DEFAULT_LIMITS)
    assert normalized == VALID_VALUES


def test_submission_must_target_the_same_formspec() -> None:
    with pytest.raises(SubmissionRejected, match="formspec_id"):
        validate_submission(
            a_formspec(), a_submission(formspec_id="audio.other.form"), limits=DEFAULT_LIMITS
        )


def test_submission_rejects_missing_required_and_unknown_fields() -> None:
    with pytest.raises(SubmissionRejected, match="use_de_esser.*required|required.*use_de_esser"):
        validate_submission(
            a_formspec(),
            a_submission(values={"processing_intensity": "balanced"}),
            limits=DEFAULT_LIMITS,
        )
    with pytest.raises(SubmissionRejected, match="unknown field"):
        validate_submission(
            a_formspec(),
            a_submission(values={**VALID_VALUES, "hacked": "value"}),
            limits=DEFAULT_LIMITS,
        )


def test_submission_rejects_null_and_display_widget_values() -> None:
    with pytest.raises(SubmissionRejected, match="null"):
        validate_submission(
            a_formspec(),
            a_submission(values={**VALID_VALUES, "notes": None}),
            limits=DEFAULT_LIMITS,
        )
    spec = a_formspec(
        fields=(
            a_field(),
            a_field(
                field_id="notice",
                widget=hc.FormWidget.RISK_NOTICE,
                label="Risk notice",
                value_schema={"type": "string"},
                options=(),
                required=False,
            ),
        )
    )
    with pytest.raises(SubmissionRejected, match="display-only"):
        validate_submission(
            spec,
            a_submission(
                values={"processing_intensity": "balanced", "use_de_esser": True, "notice": "x"}
            ),
            limits=DEFAULT_LIMITS,
        )


def test_submission_rejects_schema_violations_per_widget() -> None:
    with pytest.raises(SubmissionRejected, match="use_de_esser"):
        validate_submission(
            a_formspec(),
            a_submission(values={**VALID_VALUES, "use_de_esser": "yes"}),
            limits=DEFAULT_LIMITS,
        )
    with pytest.raises(SubmissionRejected, match="processing_intensity"):
        validate_submission(
            a_formspec(),
            a_submission(values={**VALID_VALUES, "processing_intensity": "yeet"}),
            limits=DEFAULT_LIMITS,
        )
    with pytest.raises(SubmissionRejected, match="loudness_target"):
        validate_submission(
            a_formspec(),
            a_submission(values={**VALID_VALUES, "loudness_target": -99}),
            limits=DEFAULT_LIMITS,
        )


def test_submission_rejects_duplicate_multi_select_entries_and_dirty_text() -> None:
    multi = a_field(
        field_id="picks",
        widget=hc.FormWidget.MULTI_SELECT,
        label="Picks",
        value_schema={"type": "array", "items": {"type": "string", "enum": ["a", "b"]}},
        options=(hc.FormOption(value="a", label="A"), hc.FormOption(value="b", label="B")),
    )
    spec = a_formspec(fields=(multi,))
    with pytest.raises(SubmissionRejected, match="duplicate"):
        validate_submission(
            spec,
            a_submission(formspec_id=spec.formspec_id, values={"picks": ["a", "a"]}),
            limits=DEFAULT_LIMITS,
        )
    with pytest.raises(GuardViolation):
        validate_submission(
            a_formspec(),
            a_submission(values={**VALID_VALUES, "notes": "bad\x00text"}),
            limits=DEFAULT_LIMITS,
        )


def test_submission_guards_run_before_validation() -> None:
    with pytest.raises(GuardViolation, match="max_string_length"):
        validate_submission(
            a_formspec(),
            a_submission(values={**VALID_VALUES, "notes": "x" * 999}),
            limits=GuardLimits(max_string_length=100),
        )


# ------------------------------------------------------------- idempotency


def test_submit_form_is_idempotent_for_identical_payloads() -> None:
    store: InMemoryIdempotencyStore = InMemoryIdempotencyStore()
    first = submit_form(store, a_formspec(), a_submission(), limits=DEFAULT_LIMITS)
    assert isinstance(first, SubmissionReceipt)
    assert first.accepted and not first.replayed
    second = submit_form(store, a_formspec(), a_submission(), limits=DEFAULT_LIMITS)
    assert second.replayed
    assert second.request_hash == first.request_hash
    assert len(store) == 1


def test_submit_form_detects_key_reuse_with_a_different_payload() -> None:
    store: InMemoryIdempotencyStore = InMemoryIdempotencyStore()
    submit_form(store, a_formspec(), a_submission(), limits=DEFAULT_LIMITS)
    with pytest.raises(IdempotencyConflict, match="sub-0001"):
        submit_form(
            store,
            a_formspec(),
            a_submission(values={**VALID_VALUES, "notes": "changed"}),
            limits=DEFAULT_LIMITS,
        )


def test_failed_submission_is_not_stored_and_can_be_retried() -> None:
    store: InMemoryIdempotencyStore = InMemoryIdempotencyStore()
    with pytest.raises(SubmissionRejected):
        submit_form(
            store,
            a_formspec(),
            a_submission(values={"processing_intensity": "balanced"}),
            limits=DEFAULT_LIMITS,
        )
    assert len(store) == 0
    receipt = submit_form(store, a_formspec(), a_submission(), limits=DEFAULT_LIMITS)
    assert receipt.accepted and not receipt.replayed


def test_issue_is_a_frozen_value_record() -> None:
    issue = Issue(path="$.a", message="b")
    assert str(issue) == "$.a: b"
