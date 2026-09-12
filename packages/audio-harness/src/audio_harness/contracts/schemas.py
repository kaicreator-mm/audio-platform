"""Generated JSON Schema (draft 2020-12) documents for every contract payload.

Schemas are GENERATED from the same dataclass fields the payload engine uses,
so ``CONTRACT_SCHEMAS`` can never drift from ``to_payload``/``from_payload``
(test_contract_schemas_cover_payload_properties enforces this mechanically).

These schemas exist so other languages (the React form renderer, ops tooling,
Hidden Validation packs) can validate Harness payloads without importing
Python. The Python dataclasses remain the single normative definition.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from enum import Enum
from types import UnionType
from typing import Any, Union, get_args, get_origin, get_type_hints

from .common import AUTHORING_ONLY_FIELDS
from .evidence import OperationEvidence
from .formspec import FormField, FormOption, FormSpec
from .payload import (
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
    register,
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
from .rules_ast import Rule

DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
ID_BASE = "https://audio-platform.dev/schemas/harness"


def _field_schema(hint: Any) -> dict[str, Any]:
    origin = get_origin(hint)

    if origin is Union or origin is UnionType:
        args = get_args(hint)
        nullable = any(a is type(None) for a in args)
        non_none = [a for a in args if a is not type(None)]
        if nullable and len(non_none) == 1:
            inner = _field_schema(non_none[0])
            inner_types = inner.get("type")
            if isinstance(inner_types, str):
                return {**inner, "type": [inner_types, "null"]}
            return {"anyOf": [{"type": "null"}, inner]}
        raise TypeError(f"unsupported union in contract field: {hint!r}")

    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        schema_id = _SCHEMA_IDS[hint]
        return _object_schema(hint, schema_id, root=False)

    if origin is tuple:
        elem = get_args(hint)[0]
        return {"type": "array", "items": _field_schema(elem)}

    if origin in (dict, Mapping) or hint in (dict, Mapping):
        return {"type": "object"}

    if isinstance(hint, type) and issubclass(hint, Enum):
        # StrEnum members: emit the closed value set.
        return {"type": "string", "enum": sorted(m.value for m in hint)}

    if hint is bool:
        return {"type": "boolean"}
    if hint is str:
        return {"type": "string"}
    if hint is float or hint is int:
        return {"type": "number" if hint is float else "integer"}
    raise TypeError(f"unsupported contract field type: {hint!r}")


def _required_fields(record_type: type) -> list[str]:
    required = ["schema"]
    for f in dataclasses.fields(record_type):
        if f.name in AUTHORING_ONLY_FIELDS:
            continue
        if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
            required.append(f.name)
    return required


def _object_schema(record_type: type, schema_id: str, root: bool) -> dict[str, Any]:
    key = schema_id.split("/")[0].removeprefix("apx.harness.")
    hints = get_type_hints(record_type)
    properties: dict[str, Any] = {"schema": {"const": schema_id}}
    for f in dataclasses.fields(record_type):
        if f.name in AUTHORING_ONLY_FIELDS:
            continue
        properties[f.name] = _field_schema(hints[f.name])
    schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "properties": properties,
        "required": _required_fields(record_type),
    }
    if root:
        schema["$schema"] = DRAFT_2020_12
        schema["$id"] = f"{ID_BASE}/{key}/v1.json"
        schema["title"] = record_type.__name__
    return schema


_SCHEMA_IDS: dict[type, str] = {
    HarnessPackage: SCHEMA_PACKAGE,
    HarnessVersion: SCHEMA_VERSION,
    HarnessAlias: SCHEMA_ALIAS,
    HarnessPrimitive: SCHEMA_PRIMITIVE,
    ResolvedPrimitive: SCHEMA_RESOLVED_PRIMITIVE,
    HarnessSnapshot: SCHEMA_SNAPSHOT,
    SourceRef: SCHEMA_SOURCE_REF,
    Applicability: SCHEMA_APPLICABILITY,
    ReviewMetadata: SCHEMA_REVIEW_METADATA,
    Rule: SCHEMA_RULE,
    FormSpec: SCHEMA_FORMSPEC,
    FormField: SCHEMA_FORM_FIELD,
    FormOption: SCHEMA_FORM_OPTION,
    OperationEvidence: SCHEMA_OPERATION_EVIDENCE,
}

#: name -> draft-2020-12 schema document, keyed by the schema identity's
#: record name ("package", "primitive", ...). Freezing this mapping freezes
#: the payload surface for downstream tasks and external validators.
CONTRACT_SCHEMAS: dict[str, dict[str, Any]] = {
    record_name: _object_schema(record_type, schema_id, root=True)
    for record_type, schema_id in _SCHEMA_IDS.items()
    for record_name in [schema_id.split("/")[0].removeprefix("apx.harness.")]
}

for _record_type, _schema_id in _SCHEMA_IDS.items():
    register(_record_type, _schema_id)
