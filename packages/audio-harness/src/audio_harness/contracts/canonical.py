"""The ONE canonical encoder and hasher of the Harness bounded context.

Mirrors ``media_core.canonical_data`` exactly (same allow-list, same JSON
encoding, same sha256 usage) without importing it: the dependency-direction
freeze (ADR-0033) keeps ``audio-harness`` dependency-free, and cross-package
provenance requires that both contexts hash identical content identically.

Deliberately rejected, with reasons (ADR-0013 semantics):

* ``set`` / ``frozenset`` -- no defined order, so no stable encoding
* ``Decimal`` -- would need an encoding convention; forbid until one is needed
* ``NaN`` / ``Infinity`` -- not representable in strict JSON
* non-string mapping keys -- ordering and encoding both become ambiguous

Modules must not call ``json.dumps`` for a hash themselves; two encoders means
two hashes for the same content the first time an option diverges.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any

from .errors import CanonicalizationError


def assert_canonical_data(value: Any, path: str = "$") -> None:
    """Raise :class:`CanonicalizationError` unless `value` is strict JSON."""
    if value is None or isinstance(value, (bool, int, str)):
        return
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise CanonicalizationError(f"{path}: NaN and Infinity have no strict-JSON form")
        return
    if isinstance(value, Mapping):
        for k, v in value.items():
            if not isinstance(k, str):
                raise CanonicalizationError(
                    f"{path}: mapping keys must be strings, got {type(k).__name__}"
                )
            assert_canonical_data(v, f"{path}.{k}")
        return
    if isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            assert_canonical_data(v, f"{path}[{i}]")
        return
    raise CanonicalizationError(
        f"{path}: {type(value).__name__} has no stable encoding; Harness contracts "
        "accept only null, bool, int, finite float, str, list and string-keyed mappings"
    )


def to_plain(value: Any) -> Any:
    """Convert tuples (and nested structures) to plain JSON types."""
    if isinstance(value, Mapping):
        return {k: to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    return value


def canonical_json_bytes(value: Any) -> bytes:
    """The ONLY encoder used for hashing anywhere in this package."""
    assert_canonical_data(value)
    return json.dumps(
        to_plain(value),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def content_hash(value: Any) -> str:
    """Stable sha256 over the canonical encoding; hex, 64 chars."""
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()
