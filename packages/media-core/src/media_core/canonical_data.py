"""One definition of "serialisable", shared by freeze() and every hash.

Previously there were two, and they disagreed. `freeze()` advertised "JSON-ish
data" and happily accepted `Decimal`, `set` and nested mappings; the cache key
then called `json.dumps` and blew up. So an object could be constructed
successfully and only fail later, at hash time, far from the cause.

Provenance and cache keys need serialisation that is **unique, stable and
repeatable** -- immutability in Python memory is not sufficient. Hence one
encoder, one allow-list, validated at construction rather than at use.

Deliberately rejected:

* ``set`` / ``frozenset`` -- no defined order, so no stable encoding
* ``Decimal`` -- would need an encoding convention; forbid until one is needed
* ``NaN`` / ``Infinity`` -- not representable in strict JSON
* non-string mapping keys -- ordering and encoding both become ambiguous
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from typing import Any


class NotCanonicalData(TypeError):
    """A value cannot be encoded stably, so it cannot carry provenance."""


def assert_canonical_data(value: Any, path: str = "$") -> None:
    """Raise unless `value` is exactly representable in strict JSON."""
    if value is None or isinstance(value, (bool, int, str)):
        return
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            raise NotCanonicalData(f"{path}: NaN and Infinity have no strict-JSON form")
        return
    if isinstance(value, Mapping):
        for k, v in value.items():
            if not isinstance(k, str):
                raise NotCanonicalData(
                    f"{path}: mapping keys must be strings, got {type(k).__name__}"
                )
            assert_canonical_data(v, f"{path}.{k}")
        return
    if isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            assert_canonical_data(v, f"{path}[{i}]")
        return
    raise NotCanonicalData(
        f"{path}: {type(value).__name__} has no stable encoding; provenance and "
        f"cache keys accept only null, bool, int, finite float, str, list and "
        f"string-keyed mappings"
    )


def to_plain(value: Any) -> Any:
    """Convert frozen structures back to plain JSON types."""
    if isinstance(value, Mapping):
        return {k: to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    return value


def canonical_json_bytes(value: Any) -> bytes:
    """The ONLY encoder used for hashing anywhere in the system.

    Modules must not call `json.dumps` themselves -- two encoders means two
    hashes for the same content the first time an option diverges.
    """
    assert_canonical_data(value)
    return json.dumps(
        to_plain(value),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()
