"""A closed draft-2020-12 SUBSET validator for form value schemas (P0-07).

``audio-harness`` is dependency-free (ADR-0033), so the ``jsonschema`` package
cannot be imported; this module implements exactly the keywords a form value
schema needs and FAILS CLOSED on everything else (combinators, ``$ref``,
dialect keywords...). The L3 catalog risk note is explicit: only the
PRD/FormSpec subset is allowed, to avoid unbounded expansion of the contract
surface.

Semantics pinned deliberately (mirroring python-jsonschema's test suite, MIT,
DESIGN-ONLY -- no code copied):

- ``bool`` never passes ``integer``/``number`` (it inherits ``int`` in Python).
- ``2.0`` IS a valid ``integer`` (draft 2019+ zero-fractional-part rule).
- ``pattern`` uses SEARCH semantics (ECMA ``RegExp.test``).
- numbers must be finite (NaN/Infinity are not strict JSON).
- enum/const equality distinguishes ``True`` from ``1`` (canonical encoding).
- ``format`` is an annotation, not an assertion (draft 2020-12 default).

Guards (:mod:`.guards`) bound recursion and list sizes; schema violations are
AGGREGATED into :class:`Issue` records (RJSF-style: a renderer may group them,
but the server's list is the authority).
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import TypeGuard

from ..contracts import VALUE_TYPES, canonical_json_bytes
from .errors import Issue, SchemaUnsupportedError
from .guards import DEFAULT_LIMITS, GuardLimits, GuardViolation

__all__ = ["SUPPORTED_SCHEMA_KEYWORDS", "check_schema", "validate_value"]

#: Inert annotation keywords: carried through, never asserted.
_ANNOTATION_KEYWORDS: frozenset[str] = frozenset(
    {"title", "description", "default", "examples", "$comment", "format"}
)

#: Assertion keywords implemented below. Anything else -> SchemaUnsupportedError.
SUPPORTED_SCHEMA_KEYWORDS: frozenset[str] = _ANNOTATION_KEYWORDS | {
    "type",
    "enum",
    "const",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "minLength",
    "maxLength",
    "pattern",
    "items",
    "minItems",
    "maxItems",
    "uniqueItems",
}

_NUMBER_KEYWORDS = ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf")
_COUNT_KEYWORDS = ("minLength", "maxLength", "minItems", "maxItems")


def _is_number(value: object) -> TypeGuard[float]:
    """Finite JSON number; Python ``bool`` is explicitly NOT one."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _declared_types(schema: Mapping[str, object]) -> tuple[object, ...]:
    declared = schema.get("type")
    if isinstance(declared, str):
        return (declared,)
    if isinstance(declared, list):
        return tuple(declared)
    return ()


def _check_keyword_values(schema: Mapping[str, object], path: str) -> None:
    """Malformed constraint values are declaration errors (check_schema)."""
    for entry in _declared_types(schema):
        if entry not in VALUE_TYPES:
            allowed = sorted(VALUE_TYPES)
            raise SchemaUnsupportedError(
                f"{path}: value_schema.type {entry!r} is outside the form subset {allowed}"
            )
    if "enum" in schema:
        enum = schema["enum"]
        if not isinstance(enum, list) or not enum:
            raise SchemaUnsupportedError(f"{path}: enum must be a non-empty list")
    if "const" in schema and isinstance(schema["const"], (dict, list)):
        raise SchemaUnsupportedError(f"{path}: const must be a scalar for form values")
    for keyword in _NUMBER_KEYWORDS:
        if keyword in schema and not _is_number(schema[keyword]):
            raise SchemaUnsupportedError(f"{path}: {keyword} must be a finite number")
    if "multipleOf" in schema:
        modulus = schema["multipleOf"]
        if not _is_number(modulus) or modulus <= 0:
            raise SchemaUnsupportedError(f"{path}: multipleOf must be a number > 0")
    for keyword in _COUNT_KEYWORDS:
        if keyword in schema:
            count = schema[keyword]
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise SchemaUnsupportedError(f"{path}: {keyword} must be a non-negative integer")
    if "pattern" in schema:
        pattern = schema["pattern"]
        if not isinstance(pattern, str):
            raise SchemaUnsupportedError(f"{path}: pattern must be a string")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise SchemaUnsupportedError(f"{path}: invalid pattern regex ({exc})") from exc
    if "uniqueItems" in schema and not isinstance(schema["uniqueItems"], bool):
        raise SchemaUnsupportedError(f"{path}: uniqueItems must be a boolean")


def check_schema(schema: object, *, path: str = "$", limits: GuardLimits = DEFAULT_LIMITS) -> None:
    """Fail closed unless `schema` is a mapping using ONLY supported keywords.

    Raises ``SchemaUnsupportedError`` for unknown/malformed keywords and
    ``GuardViolation`` for over-deep nesting.
    """
    _check(schema, path, limits, depth=0)


def _check(schema: object, path: str, limits: GuardLimits, *, depth: int) -> None:
    if depth > limits.max_depth:
        raise GuardViolation(f"{path}: schema nesting exceeds max_depth {limits.max_depth}")
    if not isinstance(schema, Mapping):
        raise SchemaUnsupportedError(
            f"{path}: value_schema must be a JSON Schema mapping, got {type(schema).__name__}"
        )
    unknown = sorted(set(schema) - SUPPORTED_SCHEMA_KEYWORDS)
    if unknown:
        raise SchemaUnsupportedError(
            f"{path}: malformed schema for the form runtime -- unsupported keyword(s) "
            f"{unknown}; the supported draft-2020-12 subset is closed"
        )
    _check_keyword_values(schema, path)
    if "items" in schema:
        _check(schema["items"], f"{path}.items", limits, depth=depth + 1)


# ------------------------------------------------------------------ assertions


def _matches_type(value: object, declared: object) -> bool:
    if declared == "string":
        return isinstance(value, str)
    if declared == "boolean":
        return isinstance(value, bool)
    if declared == "integer":
        if isinstance(value, bool):
            return False
        if isinstance(value, int):
            return True
        return isinstance(value, float) and math.isfinite(value) and value.is_integer()
    if declared == "number":
        return _is_number(value)
    if declared == "array":
        return isinstance(value, list)
    return False


def _check_number_assertions(
    value: float, schema: Mapping[str, object], path: str, issues: list[Issue]
) -> None:
    if "minimum" in schema:
        minimum = schema["minimum"]
        assert _is_number(minimum)
        if value < minimum:
            issues.append(Issue(path, f"value is less than the minimum of {minimum}"))
    if "maximum" in schema:
        maximum = schema["maximum"]
        assert _is_number(maximum)
        if value > maximum:
            issues.append(Issue(path, f"value is greater than the maximum of {maximum}"))
    if "exclusiveMinimum" in schema:
        bound = schema["exclusiveMinimum"]
        assert _is_number(bound)
        if value <= bound:
            issues.append(Issue(path, f"value is not greater than exclusiveMinimum {bound}"))
    if "exclusiveMaximum" in schema:
        bound = schema["exclusiveMaximum"]
        assert _is_number(bound)
        if value >= bound:
            issues.append(Issue(path, f"value is not less than exclusiveMaximum {bound}"))
    if "multipleOf" in schema:
        modulus = schema["multipleOf"]
        assert _is_number(modulus) and modulus > 0
        quotient = value / modulus
        if not (math.isfinite(quotient) and quotient == int(quotient)):
            issues.append(Issue(path, f"value is not a multiple of {modulus}"))


def _check_string_assertions(
    value: str, schema: Mapping[str, object], path: str, issues: list[Issue]
) -> None:
    length = len(value)
    if "minLength" in schema:
        minimum = schema["minLength"]
        assert isinstance(minimum, int) and not isinstance(minimum, bool)
        if length < minimum:
            issues.append(Issue(path, f"string is shorter than minLength {minimum}"))
    if "maxLength" in schema:
        maximum = schema["maxLength"]
        assert isinstance(maximum, int) and not isinstance(maximum, bool)
        if length > maximum:
            issues.append(Issue(path, f"string is longer than maxLength {maximum}"))
    if "pattern" in schema:
        pattern = schema["pattern"]
        assert isinstance(pattern, str)
        if re.search(pattern, value) is None:
            issues.append(Issue(path, f"string does not match pattern {pattern!r}"))


def _check_array_assertions(
    value: list[object],
    schema: Mapping[str, object],
    path: str,
    limits: GuardLimits,
    depth: int,
    issues: list[Issue],
) -> None:
    count = len(value)
    if count > limits.max_values:
        raise GuardViolation(
            f"{path}: array has {count} entries, exceeds max_values {limits.max_values}"
        )
    if "minItems" in schema:
        minimum = schema["minItems"]
        assert isinstance(minimum, int) and not isinstance(minimum, bool)
        if count < minimum:
            issues.append(Issue(path, f"array needs at least {minimum} items"))
    if "maxItems" in schema:
        maximum = schema["maxItems"]
        assert isinstance(maximum, int) and not isinstance(maximum, bool)
        if count > maximum:
            issues.append(Issue(path, f"array allows at most {maximum} items"))
    if schema.get("uniqueItems") is True:
        seen = {canonical_json_bytes(entry) for entry in value}
        if len(seen) != count:
            issues.append(Issue(path, "array items are not unique"))
    items = schema.get("items")
    if isinstance(items, Mapping):
        for index, entry in enumerate(value):
            issues.extend(_validate(entry, items, f"{path}[{index}]", limits, depth=depth + 1))


def _validate(
    value: object,
    schema: Mapping[str, object],
    path: str,
    limits: GuardLimits,
    *,
    depth: int,
) -> tuple[Issue, ...]:
    if depth > limits.max_depth:
        raise GuardViolation(f"{path}: value nesting exceeds max_depth {limits.max_depth}")
    unknown = sorted(set(schema) - SUPPORTED_SCHEMA_KEYWORDS)
    if unknown:  # defence in depth: never interpret an unchecked schema
        raise SchemaUnsupportedError(f"{path}: unsupported schema keyword(s) {unknown}")

    issues: list[Issue] = []
    types = _declared_types(schema)
    if types and not any(_matches_type(value, declared) for declared in types):
        expected = " or ".join(str(declared) for declared in types)
        return (Issue(path, f"expected type {expected}, got {type(value).__name__}"),)

    if "enum" in schema:
        allowed = schema["enum"]
        assert isinstance(allowed, list)
        if canonical_json_bytes(value) not in {canonical_json_bytes(e) for e in allowed}:
            issues.append(Issue(path, "value not in enum"))
    if "const" in schema and canonical_json_bytes(value) != canonical_json_bytes(schema["const"]):
        issues.append(Issue(path, "value does not equal const"))

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        _check_number_assertions(value, schema, path, issues)
    if isinstance(value, str):
        _check_string_assertions(value, schema, path, issues)
    if isinstance(value, list):
        _check_array_assertions(value, schema, path, limits, depth, issues)
    return tuple(issues)


def validate_value(
    value: object,
    schema: Mapping[str, object],
    *,
    path: str = "$",
    limits: GuardLimits = DEFAULT_LIMITS,
) -> tuple[Issue, ...]:
    """Validate a submitted value against a checked value_schema.

    Returns every issue found (empty tuple = valid). Guards raise
    ``GuardViolation``; a schema with unsupported keywords raises
    ``SchemaUnsupportedError`` (run :func:`check_schema` first for nicer paths).
    """
    return _validate(value, schema, path, limits, depth=0)
