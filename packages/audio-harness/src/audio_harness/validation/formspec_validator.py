"""Deep, server-authoritative FormSpec validation (P0-07).

The frozen contract (``audio_harness.contracts``) already guarantees shape:
closed widget allowlist, inert presentation, unique field ids, a typed
``value_schema`` per field. This module layers the RUNTIME policy on top
without loosening anything:

- every ``value_schema`` must be inside the closed draft-2020-12 subset
  (:mod:`.json_schema`), so submissions can always be validated mechanically;
- widget/value-schema coherence is pinned (a single_select's enum IS its
  option values; a range slider has numeric bounds; a toggle is boolean...);
- display-only widgets are never ``required`` (their value cannot be
  submitted -- a required display field would make every submission invalid);
- guards bound field/option counts, payload size, depth and text.

Findings are AGGREGATED (RJSF-style) into one ``FormSpecInvalid`` carrying
every :class:`Issue`; budget overruns raise ``GuardViolation`` immediately.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import TypeGuard

from ..contracts import FormSpec, FormWidget, from_payload, to_payload
from .errors import FormSpecInvalid, Issue, SchemaUnsupportedError
from .guards import DEFAULT_LIMITS, GuardLimits, GuardViolation, scan_payload
from .json_schema import check_schema

__all__ = ["DISPLAY_WIDGETS", "OPTION_WIDGETS", "validate_formspec", "validate_formspec_payload"]

#: Widgets whose value is one of a fixed set of pre-generated options.
OPTION_WIDGETS: frozenset[FormWidget] = frozenset(
    {
        FormWidget.SINGLE_SELECT,
        FormWidget.MULTI_SELECT,
        FormWidget.COMPARISON,
        FormWidget.DECISION_TABLE,
    }
)

#: Display-only widgets: they inform the user and take no decision value.
DISPLAY_WIDGETS: frozenset[FormWidget] = frozenset({FormWidget.EXPLANATION, FormWidget.RISK_NOTICE})

_SINGLE_VALUE_OPTION_WIDGETS = OPTION_WIDGETS - {FormWidget.MULTI_SELECT}


def _is_number(value: object) -> TypeGuard[float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _as_number(value: object) -> float | None:
    return float(value) if _is_number(value) else None


def _string_enum_issue(field_id: str, what: str) -> Issue:
    return Issue(
        f"$.{field_id}",
        f"{what} must declare type string with an enum exactly equal to the option values",
    )


def _array_enum_issue(field_id: str) -> Issue:
    return Issue(
        f"$.{field_id}",
        "multi_select must declare type array with items {type: string, enum} "
        "exactly equal to the option values",
    )


def _check_option_coherence(
    field_id: str,
    widget: FormWidget,
    schema: Mapping[str, object],
    option_values: list[str],
    issues: list[Issue],
) -> None:
    if len(set(option_values)) != len(option_values):
        issues.append(Issue(f"$.{field_id}", "duplicate option values"))
    if widget is FormWidget.MULTI_SELECT:
        items = schema.get("items")
        enum = items.get("enum") if isinstance(items, Mapping) else None
        if (
            schema.get("type") != "array"
            or not isinstance(items, Mapping)
            or items.get("type") != "string"
            or not isinstance(enum, list)
            or not all(isinstance(entry, str) for entry in enum)
            or sorted(enum) != sorted(option_values)
        ):
            issues.append(_array_enum_issue(field_id))
        return
    enum = schema.get("enum")
    if (
        schema.get("type") != "string"
        or not isinstance(enum, list)
        or not all(isinstance(entry, str) for entry in enum)
        or sorted(enum) != sorted(option_values)
    ):
        issues.append(_string_enum_issue(field_id, "single-value option widget"))


_TYPE_BY_WIDGET: dict[FormWidget, frozenset[str]] = {
    FormWidget.TOGGLE: frozenset({"boolean"}),
    FormWidget.NUMBER: frozenset({"number", "integer"}),
    FormWidget.RANGE: frozenset({"number", "integer"}),
    FormWidget.TAG_PICKER: frozenset({"array"}),
    FormWidget.WAVEFORM_REGION: frozenset({"array"}),
    FormWidget.ASSET_PICKER: frozenset({"string"}),
    FormWidget.VERSION_PICKER: frozenset({"string"}),
    FormWidget.REFERENCE_PICKER: frozenset({"string"}),
    FormWidget.TEXT_SHORT: frozenset({"string"}),
    FormWidget.EXPLANATION: frozenset({"string"}),
    FormWidget.RISK_NOTICE: frozenset({"string"}),
}

_ARRAY_ITEM_TYPES: dict[FormWidget, str] = {
    FormWidget.TAG_PICKER: "string",
    FormWidget.WAVEFORM_REGION: "number",
}


def _check_widget_coherence(
    field_id: str,
    widget: FormWidget,
    schema: Mapping[str, object],
    option_values: list[str],
    required: bool,
    issues: list[Issue],
) -> None:
    if widget in _TYPE_BY_WIDGET:
        expected = _TYPE_BY_WIDGET[widget]
        if schema.get("type") not in expected:
            issues.append(
                Issue(
                    f"$.{field_id}",
                    f"{widget.value} widget requires value type {' or '.join(sorted(expected))}",
                )
            )
    if widget is FormWidget.RANGE:
        low = _as_number(schema.get("minimum"))
        high = _as_number(schema.get("maximum"))
        if low is None or high is None or low > high:
            issues.append(
                Issue(f"$.{field_id}", "range widget requires numeric minimum <= maximum")
            )
    if widget in _ARRAY_ITEM_TYPES:
        items = schema.get("items")
        if not (isinstance(items, Mapping) and items.get("type") == _ARRAY_ITEM_TYPES[widget]):
            issues.append(
                Issue(
                    f"$.{field_id}",
                    f"{widget.value} widget requires items of type {_ARRAY_ITEM_TYPES[widget]}",
                )
            )
    if widget in OPTION_WIDGETS and option_values:
        _check_option_coherence(field_id, widget, schema, option_values, issues)
    if widget in OPTION_WIDGETS and not option_values:
        issues.append(
            Issue(
                f"$.{field_id}", f"{widget.value} widget requires at least one pre-generated option"
            )
        )
    if widget in DISPLAY_WIDGETS and required:
        issues.append(
            Issue(
                f"$.{field_id}",
                "display-only widget must not be required: its value cannot be submitted",
            )
        )


def validate_formspec(spec: FormSpec, *, limits: GuardLimits = DEFAULT_LIMITS) -> None:
    """Deep-validate a decoded FormSpec; raises FormSpecInvalid on any issue."""
    if len(spec.fields) > limits.max_fields:
        raise GuardViolation(
            f"$({spec.formspec_id}): {len(spec.fields)} fields exceed max_fields "
            f"{limits.max_fields}"
        )
    scan_payload(to_payload(spec), what=f"formspec {spec.formspec_id}", limits=limits)

    issues: list[Issue] = []
    for form_field in spec.fields:
        field_id = form_field.field_id
        if len(form_field.options) > limits.max_options_per_field:
            raise GuardViolation(
                f"$.{field_id}: {len(form_field.options)} options exceed "
                f"max_options_per_field {limits.max_options_per_field}"
            )
        try:
            check_schema(form_field.value_schema, path=f"$.{field_id}", limits=limits)
        except SchemaUnsupportedError as exc:
            issues.append(Issue(f"$.{field_id}", str(exc)))
            continue
        _check_widget_coherence(
            field_id,
            form_field.widget,
            form_field.value_schema,
            [option.value for option in form_field.options],
            form_field.required,
            issues,
        )
    if issues:
        raise FormSpecInvalid(issues)


def validate_formspec_payload(
    payload: Mapping[str, object], *, limits: GuardLimits = DEFAULT_LIMITS
) -> FormSpec:
    """Guard and strictly decode a raw FormSpec payload, then deep-validate it.

    Guards run first (hostile bytes never reach the decoder); contract decoding
    raises the frozen ``ContractValidationError``/``SchemaVersionError``; deep
    coherence failures raise ``FormSpecInvalid``. Returns the decoded FormSpec.
    """
    scan_payload(payload, what="formspec payload", limits=limits)
    spec = from_payload(FormSpec, payload)
    validate_formspec(spec, limits=limits)
    return spec
