"""Shared scalar parsing/validation helpers for contract records.

Kept free of record imports so ``records`` and ``rules_ast`` can both use it
without cycles.
"""

from __future__ import annotations

import re

from .errors import ContractValidationError

#: Lowercase dotted/hyphen identifier (package, primitive, rule, alias target).
IDENTIFIER_RE = re.compile(r"^[a-z0-9_][a-z0-9_.-]*$")

#: Dotted path for rule ``var`` references and form field ids.
FIELD_PATH_RE = re.compile(r"^[a-z0-9_]+(?:\.[a-z0-9_]+)*$")

#: Strict-ish semver for HarnessVersion.
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")

#: RFC-3339 timestamp with explicit UTC offset (also accepts trailing Z).
RFC3339_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")

#: Authoring-only fields: registry-side state that never enters a contract
#: payload or schema (see payload.py; consumed by P0-03 persistence).
AUTHORING_ONLY_FIELDS: frozenset[str] = frozenset({"notes", "review", "confidence"})


def _identifier(value: object, what: str) -> str:
    if not isinstance(value, str) or not IDENTIFIER_RE.match(value):
        raise ContractValidationError(
            f"{what} must be a lowercase dotted identifier, got {value!r}"
        )
    if value.endswith((".", "-")):
        raise ContractValidationError(f"{what} must not end with '.' or '-': {value!r}")
    return value


def _non_empty(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractValidationError(f"{what} must be a non-empty string")
    return value


def _timestamp(value: object, what: str) -> str:
    if not isinstance(value, str) or not RFC3339_RE.match(value):
        raise ContractValidationError(
            f"{what} must be an RFC-3339 timestamp with explicit offset, got {value!r}"
        )
    return value


def _tokens(values: object, what: str) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise ContractValidationError(f"{what} must be a sequence of strings")
    out = tuple(_identifier(v, f"{what} entry") for v in values)
    if len(set(out)) != len(out):
        raise ContractValidationError(f"{what} must not contain duplicates")
    return out
