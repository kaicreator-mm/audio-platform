"""FormSpec contract: allowlisted widgets, server-authoritative validation
(PRD section 18; ADR-008; L2 evidence section 3).

An LLM may only ever PRODUCE a FormSpec -- a constrained data structure. It can
never ship markup, scripts or arbitrary components: the widget vocabulary is a
closed allowlist, presentation hints are inert lowercase snake_case scalars,
and every field carries a JSON Schema (``value_schema``) that the server (not
the client, not the LLM) validates submissions against (P0-07).

What is deliberately NOT here: planner request/response DTOs, submission
records, idempotency and size guards. Those are P0-07 deliverables layered ON
top of this frozen shape.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from .canonical import assert_canonical_data
from .common import FIELD_PATH_RE, _identifier, _non_empty
from .errors import ContractValidationError
from .vocabularies import coerce_enum

#: JSON Schema ``type`` values a field's value may take. Objects are
#: deliberately NOT expressible as form values: structured decisions are
#: modelled with the dedicated widgets (decision_table, comparison), not with
#: free-form nested payloads.
VALUE_TYPES: frozenset[str] = frozenset({"string", "number", "integer", "boolean", "array"})

#: Presentation hint keys that would smuggle executable or networked content
#: into a renderer. Combined with the snake_case + scalar-only constraints this
#: makes injection attempts structurally invalid data.
FORBIDDEN_PRESENTATION_KEYS: frozenset[str] = frozenset(
    {
        "html",
        "script",
        "javascript",
        "js",
        "code",
        "eval",
        "expression",
        "template",
        "style",
        "src",
        "href",
        "url",
        "action",
        "formaction",
        "iframe",
        "object",
        "embed",
        "link",
        "meta",
    }
)


class FormWidget(StrEnum):
    """The complete allowlist of renderable form components (PRD 18.2).

    The deterministic React renderer (P0-10) implements exactly these; anything
    outside the allowlist is rejected at the contract boundary, so an LLM can
    never introduce a new component, let alone executable markup.
    """

    SINGLE_SELECT = "single_select"
    MULTI_SELECT = "multi_select"
    TOGGLE = "toggle"
    NUMBER = "number"
    RANGE = "range"
    TAG_PICKER = "tag_picker"
    ASSET_PICKER = "asset_picker"
    VERSION_PICKER = "version_picker"
    REFERENCE_PICKER = "reference_picker"
    WAVEFORM_REGION = "waveform_region"
    COMPARISON = "comparison"
    DECISION_TABLE = "decision_table"
    TEXT_SHORT = "text_short"
    EXPLANATION = "explanation"
    RISK_NOTICE = "risk_notice"


#: Widgets whose value is one of a fixed set of options.
_OPTION_WIDGETS: frozenset[FormWidget] = frozenset(
    {
        FormWidget.SINGLE_SELECT,
        FormWidget.MULTI_SELECT,
        FormWidget.COMPARISON,
        FormWidget.DECISION_TABLE,
    }
)

#: Display-only widgets: they inform the user and carry no decision value.
_DISPLAY_WIDGETS: frozenset[FormWidget] = frozenset(
    {FormWidget.EXPLANATION, FormWidget.RISK_NOTICE}
)

_SCALARS = (bool, int, float, str)


def _validate_value_schema(value_schema: object, field_id: str) -> dict[str, object]:
    """Minimal structural validation of a field's JSON Schema.

    Deep JSON Schema validation of SUBMISSIONS is P0-07's job; the contract
    only guarantees the declaration is a typed object schema with a known
    value type, so a renderer can always decide how to present a field.
    """
    if not isinstance(value_schema, Mapping):
        raise ContractValidationError(
            f"field {field_id}: value_schema must be a JSON Schema mapping"
        )
    assert_canonical_data(value_schema, f"field({field_id}).value_schema")
    declared = value_schema.get("type")
    if not isinstance(declared, str) or declared not in VALUE_TYPES:
        allowed = sorted(VALUE_TYPES)
        raise ContractValidationError(
            f"field {field_id}: value_schema.type must be one of {allowed}, "
            f"got {declared!r} (form values are constrained JSON, never objects)"
        )
    return dict(value_schema)


def _validate_presentation(presentation: Mapping[str, object], field_id: str) -> dict[str, object]:
    for key, value in presentation.items():
        if not isinstance(key, str) or not FIELD_PATH_RE.match(key):
            raise ContractValidationError(
                f"field {field_id}: presentation keys must be lowercase "
                f"snake_case identifiers, got {key!r}"
            )
        if key in FORBIDDEN_PRESENTATION_KEYS or key.startswith("on"):
            raise ContractValidationError(
                f"field {field_id}: presentation key {key!r} is forbidden "
                "(presentation hints are inert display metadata)"
            )
        if value is not None and not isinstance(value, _SCALARS):
            raise ContractValidationError(
                f"field {field_id}: presentation values must be scalars, "
                f"got {type(value).__name__} for {key!r}"
            )
    return dict(presentation)


@dataclass(frozen=True)
class FormOption:
    """One pre-generated choice (PRD UX-03: precomputed choice)."""

    value: str
    label: str
    hint: str = ""

    def __post_init__(self) -> None:
        _non_empty(self.value, "option.value")
        _non_empty(self.label, "option.label")
        if not isinstance(self.hint, str):
            raise ContractValidationError("option.hint must be a string")


@dataclass(frozen=True)
class FormField:
    """A single allowlisted question. ``value_schema`` is the server's
    authoritative submission contract; ``presentation`` is inert metadata the
    renderer may use but the validator ignores."""

    field_id: str
    widget: FormWidget
    label: str
    value_schema: Mapping[str, object]
    required: bool = True
    options: tuple[FormOption, ...] = ()
    presentation: Mapping[str, object] = field(default_factory=dict)
    help_text: str = ""

    def __post_init__(self) -> None:
        _identifier(self.field_id, "field_id")
        object.__setattr__(self, "widget", coerce_enum(FormWidget, self.widget, "form widget"))
        _non_empty(self.label, "field label")
        object.__setattr__(
            self,
            "value_schema",
            _validate_value_schema(self.value_schema, self.field_id),
        )
        object.__setattr__(
            self,
            "presentation",
            _validate_presentation(self.presentation, self.field_id),
        )
        for option in self.options:
            if not isinstance(option, FormOption):
                raise ContractValidationError("options must contain FormOption records")
        if self.options and self.widget not in _OPTION_WIDGETS:
            raise ContractValidationError(
                f"field {self.field_id}: widget {self.widget.value!r} does not take fixed options"
            )
        if not isinstance(self.help_text, str):
            raise ContractValidationError("help_text must be a string")


@dataclass(frozen=True)
class FormSpec:
    """A complete structured form: the ONLY shape an LLM may emit instead of
    chat (PRD section 18). Rendering is deterministic; validation is
    server-authoritative."""

    formspec_id: str
    title: str
    fields: tuple[FormField, ...]
    description: str = ""

    def __post_init__(self) -> None:
        _identifier(self.formspec_id, "formspec_id")
        _non_empty(self.title, "form title")
        if not isinstance(self.description, str):
            raise ContractValidationError("form description must be a string")
        if not isinstance(self.fields, (tuple, list)) or not self.fields:
            raise ContractValidationError("a FormSpec requires at least one field")
        seen: set[str] = set()
        for f in self.fields:
            if not isinstance(f, FormField):
                raise ContractValidationError("fields must contain FormField records")
            if f.field_id in seen:
                raise ContractValidationError(f"duplicate field_id {f.field_id!r} in FormSpec")
            seen.add(f.field_id)
