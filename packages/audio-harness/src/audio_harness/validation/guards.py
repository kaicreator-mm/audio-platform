"""Size, depth and text-sanitize guards for untrusted form payloads (P0-07).

Guards run BEFORE any decoding or schema work: a hostile payload must never
reach the validator at all. Two failure meanings are separated on purpose:

- non-JSON-shaped data (sets, Decimals, NaN...) stays a contract-level
  :class:`~audio_harness.contracts.errors.CanonicalizationError`;
- JSON-shaped data that is merely too big / too deep / dirty raises
  :class:`GuardViolation`.

Limits are product constants (``DEFAULT_LIMITS``); callers may pass a tighter
``GuardLimits`` per boundary. Depths and counts are enforced while walking, so
guard work itself is bounded by the limits it enforces.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ..contracts import assert_canonical_data, canonical_json_bytes
from .errors import GuardViolation

__all__ = ["DEFAULT_LIMITS", "GuardLimits", "check_text", "scan_payload"]


@dataclass(frozen=True)
class GuardLimits:
    """Closed set of payload bounds. Every field is load-bearing."""

    #: Serialized canonical JSON bytes of one payload (formspec, submission...).
    max_payload_bytes: int = 256 * 1024
    #: Maximum nesting depth of any value inside a payload.
    max_depth: int = 16  # aligned with the rule AST depth budget (MAX_AST_DEPTH)
    #: Maximum length of a single string value.
    max_string_length: int = 10_000
    #: Maximum number of FormFields in one FormSpec.
    max_fields: int = 64
    #: Maximum number of FormOptions on one option-widget field.
    max_options_per_field: int = 64
    #: Maximum scalars inside one payload / entries in one array value.
    max_values: int = 256


DEFAULT_LIMITS = GuardLimits()

#: C0 control characters that are legitimate inside form text.
_ALLOWED_CONTROL_CHARS = frozenset("\t\n\r")


def check_text(value: str, path: str, limits: GuardLimits) -> None:
    """Reject oversized, non-UTF-8-encodable or control-character text.

    Lone surrogates cannot be persisted (they break UTF-8), control characters
    (except tab/newline/carriage-return) break terminals, log lines and
    renderers. This is a data-integrity guard, NOT a markup filter: the frozen
    contract already makes markup inexpressible, and the deterministic renderer
    (P0-10) draws text as text.
    """
    if len(value) > limits.max_string_length:
        raise GuardViolation(
            f"{path}: string length {len(value)} exceeds max_string_length "
            f"{limits.max_string_length}"
        )
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise GuardViolation(f"{path}: string is not UTF-8 encodable (lone surrogate?)") from exc
    for ch in value:
        code = ord(ch)
        if (code < 32 and ch not in _ALLOWED_CONTROL_CHARS) or code == 127 or 128 <= code <= 159:
            raise GuardViolation(f"{path}: control character U+{code:04X} is not allowed")


def _walk(value: object, path: str, limits: GuardLimits, depth: int) -> int:
    """Depth-bounded walk; returns the number of scalar values seen."""
    if depth > limits.max_depth:
        raise GuardViolation(f"{path}: nesting depth {depth} exceeds max_depth {limits.max_depth}")
    if value is None or isinstance(value, (bool, int, float)):
        return 1
    if isinstance(value, str):
        check_text(value, path, limits)
        return 1
    if isinstance(value, Mapping):
        total = 0
        for key, item in value.items():
            total += _walk(item, f"{path}.{key}", limits, depth + 1)
            if total > limits.max_values:
                raise GuardViolation(f"{path}: more than max_values ({limits.max_values}) entries")
        return total
    if isinstance(value, (list, tuple)):
        total = 0
        for index, item in enumerate(value):
            total += _walk(item, f"{path}[{index}]", limits, depth + 1)
            if total > limits.max_values:
                raise GuardViolation(f"{path}: more than max_values ({limits.max_values}) entries")
        return total
    return 1  # unreachable: assert_canonical_data already rejected other types


def scan_payload(value: object, *, what: str, limits: GuardLimits = DEFAULT_LIMITS) -> int:
    """Fully guard an untrusted payload; returns its canonical size in bytes.

    Raises ``CanonicalizationError`` for non-JSON data and ``GuardViolation``
    for anything over the limits. The canonical size is also the exact input
    to ``content_hash`` -- callers hash exactly what they scanned.
    """
    assert_canonical_data(value, what)
    count = _walk(value, f"$({what})", limits, 0)
    if count > limits.max_values:
        raise GuardViolation(f"$({what}): more than max_values ({limits.max_values}) entries")
    size = len(canonical_json_bytes(value))
    if size > limits.max_payload_bytes:
        raise GuardViolation(
            f"$({what}): payload is {size} bytes, exceeds max_payload_bytes "
            f"{limits.max_payload_bytes}"
        )
    return size
