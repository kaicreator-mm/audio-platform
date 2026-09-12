"""Canonical payload encoding/decoding and schema identity registry.

Every contract record serialises to a plain JSON payload whose FIRST key is
``"schema"``: a versioned identity string (``apx.harness.<name>/v1``). Decoding
is strict -- unknown schema identity, unknown fields and missing required
fields are rejected, so payload drift cannot sneak through a boundary.

AUTHORING_ONLY_FIELDS (``notes`` / ``review`` / ``confidence``) are dataclass
fields on the authoring record but are NOT part of the payload surface: they
are registry-side state (P0-03), they never reach the JSON Schema and they
never influence content hashes. A payload that carries them is rejected.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from enum import Enum
from types import UnionType
from typing import TypeVar, Union, get_args, get_origin, get_type_hints

from .canonical import assert_canonical_data
from .common import AUTHORING_ONLY_FIELDS  # noqa: F401  (re-exported surface)
from .errors import ContractValidationError, SchemaVersionError

T = TypeVar("T", bound=object)

# ---------------------------------------------------------------------------
# Schema identity: the frozen v1 contract names. ANY breaking change to a
# payload shape bumps CONTRACTS_VERSION, mints ``/v2`` identities and adds new
# constants -- it never silently reinterprets ``/v1`` (release gate HARN-01).
# ---------------------------------------------------------------------------

CONTRACTS_VERSION = "1"

SCHEMA_PACKAGE = "apx.harness.package/v1"
SCHEMA_VERSION = "apx.harness.version/v1"
SCHEMA_ALIAS = "apx.harness.alias/v1"
SCHEMA_SNAPSHOT = "apx.harness.snapshot/v1"
SCHEMA_PRIMITIVE = "apx.harness.primitive/v1"
SCHEMA_RESOLVED_PRIMITIVE = "apx.harness.resolved-primitive/v1"
SCHEMA_RULE = "apx.harness.rule/v1"
SCHEMA_FORMSPEC = "apx.harness.formspec/v1"
SCHEMA_OPERATION_EVIDENCE = "apx.harness.operation-evidence/v1"

#: Identity strings for nested value records (not roots of a document tree).
SCHEMA_SOURCE_REF = "apx.harness.source-ref/v1"
SCHEMA_APPLICABILITY = "apx.harness.applicability/v1"
SCHEMA_REVIEW_METADATA = "apx.harness.review-metadata/v1"
SCHEMA_FORM_FIELD = "apx.harness.form-field/v1"
SCHEMA_FORM_OPTION = "apx.harness.form-option/v1"

_SCHEMA_BY_RECORD: dict[type, str] = {}
_RECORD_BY_SCHEMA: dict[str, type] = {}


def register(record_type: type, schema_id: str) -> None:
    """Wire a record type to its payload schema identity (done by schemas.py)."""
    _SCHEMA_BY_RECORD[record_type] = schema_id
    _RECORD_BY_SCHEMA[schema_id] = record_type


def schema_id_of(record_type: type) -> str:
    try:
        return _SCHEMA_BY_RECORD[record_type]
    except KeyError:
        raise TypeError(f"{record_type.__name__} is not a registered contract record") from None


def _plain(value: object) -> object:
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return to_payload(value)
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def to_payload(record: object) -> dict[str, object]:
    """Canonical JSON payload of a contract record (all contract fields,
    stable order, authoring-only fields excluded)."""
    record_type = type(record)
    payload: dict[str, object] = {"schema": schema_id_of(record_type)}
    for f in dataclasses.fields(record_type):  # type: ignore[arg-type]
        if f.name in AUTHORING_ONLY_FIELDS:
            continue
        payload[f.name] = _plain(getattr(record, f.name))
    return payload


def _decode(hint: object, value: object, field_name: str, record_name: str) -> object:
    origin = get_origin(hint)

    if origin is Union or origin is UnionType:
        args = [a for a in get_args(hint) if a is not type(None)]
        if value is None:
            if any(a is type(None) for a in get_args(hint)):
                return None
            raise ContractValidationError(f"{record_name}.{field_name}: null is not allowed")
        if len(args) != 1:
            raise ContractValidationError(f"{record_name}.{field_name}: unsupported union type")
        return _decode(args[0], value, field_name, record_name)

    if isinstance(hint, type) and issubclass(hint, Enum):
        try:
            return hint(value)
        except ValueError:
            members = ", ".join(m.value for m in hint)
            raise ContractValidationError(
                f"{record_name}.{field_name}: unknown {hint.__name__} value "
                f"{value!r} (expected one of: {members})"
            ) from None

    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        if not isinstance(value, dict):
            raise ContractValidationError(
                f"{record_name}.{field_name}: expected a payload object for {hint.__name__}"
            )
        return from_payload(hint, value)

    if origin is tuple:
        (elem, rest) = get_args(hint)
        if rest is not Ellipsis:
            raise ContractValidationError(
                f"{record_name}.{field_name}: only homogeneous tuples are supported"
            )
        if not isinstance(value, list):
            raise ContractValidationError(f"{record_name}.{field_name}: expected a list payload")
        return tuple(_decode(elem, item, field_name, record_name) for item in value)

    if origin in (dict, Mapping) or hint in (dict, Mapping):
        if not isinstance(value, dict):
            raise ContractValidationError(f"{record_name}.{field_name}: expected a mapping payload")
        assert_canonical_data(value, f"{record_name}.{field_name}")
        return dict(value)

    return value


def from_payload(record_type: type[T], payload: Mapping[str, object]) -> T:
    """Strictly decode a payload into a frozen record, re-validating everything.

    Raises :class:`SchemaVersionError` on identity mismatch and
    :class:`ContractValidationError` on unknown/missing fields or bad values.
    """
    expected = schema_id_of(record_type)
    if not isinstance(payload, Mapping):
        raise ContractValidationError(
            f"{record_type.__name__}: payload must be a mapping, got {type(payload).__name__}"
        )
    got = payload.get("schema")
    if got != expected:
        raise SchemaVersionError(
            f"{record_type.__name__}: payload schema {got!r} does not match expected {expected!r}"
        )
    hints = get_type_hints(record_type)
    record_fields = dataclasses.fields(record_type)  # type: ignore[arg-type]
    contract_names = {f.name for f in record_fields if f.name not in AUTHORING_ONLY_FIELDS}
    unknown = (set(payload) - contract_names) - {"schema"}
    if unknown:
        authoring = sorted(unknown & AUTHORING_ONLY_FIELDS)
        extra = sorted(unknown - AUTHORING_ONLY_FIELDS)
        raise ContractValidationError(
            f"{record_type.__name__}: unknown payload field(s) {extra}"
            + (
                f" (authoring state never travels in a contract payload: {authoring})"
                if authoring
                else ""
            )
        )
    kwargs: dict[str, object] = {}
    for f in record_fields:
        if f.name in AUTHORING_ONLY_FIELDS or f.name == "schema":
            continue
        if f.name not in payload:
            has_default = not (
                f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
            )
            if has_default:
                continue
            raise ContractValidationError(
                f"{record_type.__name__}: missing required payload field {f.name!r}"
            )
        kwargs[f.name] = _decode(hints[f.name], payload[f.name], f.name, record_type.__name__)
    return record_type(**kwargs)  # type: ignore[return-value]


def contract_field_names(record_type: type) -> tuple[str, ...]:
    """Field names that travel in the payload (authoring-only fields removed)."""
    return tuple(
        f.name for f in dataclasses.fields(record_type) if f.name not in AUTHORING_ONLY_FIELDS
    )


# Registering the schema identities requires the JSON Schemas to exist; they
# are generated once here so that importing this module fully wires the
# contract surface (records -> payload -> schemas, no cycles at runtime).
from . import schemas as _schemas  # noqa: E402  (deliberate final wiring)

CONTRACT_SCHEMAS = _schemas.CONTRACT_SCHEMAS
