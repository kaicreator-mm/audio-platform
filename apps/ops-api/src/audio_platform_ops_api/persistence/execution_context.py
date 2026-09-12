"""Per-context engine binding for the Harness registry unit of work.

Mirrors ``burmese_music.persistence.execution_context`` but keeps its own
``ContextVar``: the Harness registry is a separate bounded context whose unit
of work must never observe (or be observed through) the compatibility
library's transaction binding, and vice versa.
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Any

_current_bound_engine: ContextVar[Any | None] = ContextVar(
    "audio_platform_ops_api_harness_bound_engine", default=None
)


def bound_engine() -> Any | None:
    """Return this context's bound engine override, or ``None``."""
    return _current_bound_engine.get()


def set_bound_engine(engine: Any) -> Token[Any | None]:
    """Bind ``engine`` for the current context; caller must reset it."""
    return _current_bound_engine.set(engine)


def reset_bound_engine(token: Token[Any | None]) -> None:
    _current_bound_engine.reset(token)
