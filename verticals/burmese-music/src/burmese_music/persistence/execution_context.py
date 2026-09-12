"""Per-context engine binding for the command unit of work.

The SQL repository exposes ``engine`` as a property that resolves to the
current context's bound engine when a unit of work is active and otherwise to
the repository's real engine.  The override lives in a ``ContextVar``, so a
thread/request only ever observes its own unit-of-work connection and no
process-shared object is mutated.  Only :class:`RepositoryUnitOfWork` sets and
clears the override, and it is always reset in a ``finally``-guaranteed path.
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Any

_current_bound_engine: ContextVar[Any | None] = ContextVar(
    "audio_platform_bound_engine", default=None
)


def bound_engine() -> Any | None:
    """Return this context's bound engine override, or ``None``."""
    return _current_bound_engine.get()


def set_bound_engine(engine: Any) -> Token[Any | None]:
    """Bind ``engine`` for the current context; caller must reset it."""
    return _current_bound_engine.set(engine)


def reset_bound_engine(token: Token[Any | None]) -> None:
    _current_bound_engine.reset(token)
