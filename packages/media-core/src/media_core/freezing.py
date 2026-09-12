"""Deep immutability.

`@dataclass(frozen=True)` only blocks rebinding the attribute. It does nothing
about the contents:

    op.parameters["gain"] = 2      # works, silently

That was not a style problem. `AnalysisArtifact.cache_key` is computed from
`parameters`, so mutating a stored artifact changed its own cache key while the
store still indexed the old one -- a record claiming to be immutable corrupted
the index that pointed at it. Since these same types carry provenance, the
credibility of provenance was fictional.

Callers still pass ordinary dicts and lists; freezing happens in `__post_init__`
via `freeze_fields`, so no adapter has to change how it builds arguments.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterator, Mapping
from typing import Any

from .canonical_data import assert_canonical_data, to_plain

_SCALARS = (str, int, float, bool, type(None))


class NotFreezable(TypeError):
    """Raised for values that cannot be represented as immutable JSON-ish data."""


class FrozenMapping(Mapping[str, Any], Hashable):
    """An immutable, hashable mapping with stable ordering by key."""

    __slots__ = ("_data", "_hash")

    def __init__(self, data: Mapping[str, Any]) -> None:
        # ``freeze`` validates before reaching this constructor, but the
        # public ``FrozenMapping`` type can also be instantiated directly.
        # Keep that path on the same canonical-data contract instead of
        # allowing mixed keys or non-encodable values to fail later in sort or
        # hashing with an unrelated exception.
        assert_canonical_data(data)
        object.__setattr__(self, "_data", {k: _freeze(v) for k, v in sorted(data.items())})
        object.__setattr__(self, "_hash", None)

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __hash__(self) -> int:
        if self._hash is None:
            object.__setattr__(self, "_hash", hash(tuple(self._data.items())))
        return self._hash  # type: ignore[return-value]

    def __setitem__(self, *_: Any) -> None:
        raise TypeError("FrozenMapping is immutable")

    def __delitem__(self, *_: Any) -> None:
        raise TypeError("FrozenMapping is immutable")

    def __setattr__(self, *_: Any) -> None:
        raise AttributeError("FrozenMapping is immutable")

    def __repr__(self) -> str:
        return f"FrozenMapping({dict(self._data)!r})"

    def to_dict(self) -> dict[str, Any]:
        """A mutable copy, for serialisation. Never the internal storage."""
        # ``freeze`` recursively turns mappings into ``FrozenMapping`` and
        # sequences into tuples.  Delegate the inverse operation to the same
        # recursive shape walker used by the canonical encoder so nested
        # mappings inside sequences are not leaked back to callers.
        return to_plain(self)


def freeze(value: Any) -> Any:
    """Recursively convert to an immutable, hashable equivalent.

    Validates encodability up front: **if it can be frozen it can be hashed.**
    The alternative -- construct now, explode at cache-key time -- puts the
    failure far away from its cause.
    """
    assert_canonical_data(value)
    return _freeze(value)


def _freeze(value: Any) -> Any:
    if isinstance(value, _SCALARS):
        return value
    if isinstance(value, FrozenMapping):
        return value
    if isinstance(value, Mapping):
        return FrozenMapping(value)
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    raise NotFreezable(
        f"{type(value).__name__} cannot be frozen; see canonical_data for the allowed set"
    )


def freeze_fields(instance: Any, *names: str) -> None:
    """Call from __post_init__ of a frozen dataclass."""
    for name in names:
        object.__setattr__(instance, name, freeze(getattr(instance, name)))


EMPTY = FrozenMapping({})
