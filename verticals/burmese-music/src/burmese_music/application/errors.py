"""Explicit application error taxonomy for expected failures.

Every error in this module is a *known* application error: raising one means
the caller misused the API or the request conflicts with durable state, and
the transport layer maps it to a stable 4xx code.  Anything not deriving from
:class:`ApplicationError` is treated as an unexpected internal failure and
must surface as 500 with a correlation id.  Nothing in this module imports
FastAPI/HTTP machinery; transport mapping lives in the composition root.
"""

from __future__ import annotations


class ApplicationError(RuntimeError):
    """Base error raised by an application command."""


class InvalidRequest(ApplicationError):
    """The request itself is invalid (validation, malformed input).

    Transport mapping: 400 ``invalid_request``.
    """


class NotFound(ApplicationError):
    """A requested domain resource is absent.

    Transport mapping: 404 ``not_found``.
    """


class Forbidden(ApplicationError):
    """The caller is not authorized for the requested operation.

    Transport mapping: 403 ``forbidden``.
    """


class ApplicationConflict(ApplicationError):
    """An idempotency, revision, content, or state conflict.

    ``code`` is the stable machine-readable code already consumed by clients;
    common values are ``content_conflict``, ``revision_conflict``,
    ``state_conflict``, ``idempotency_conflict`` and ``run_closed``.
    """

    def __init__(self, message: str, *, code: str = "conflict") -> None:
        super().__init__(message)
        self.code = code


class CapabilityUnavailable(ApplicationError):
    """A capability deliberately kept behind a human or provider gate.

    Transport mapping: 422 with the configured code.
    """

    def __init__(self, message: str, *, code: str = "capability_unavailable") -> None:
        super().__init__(message)
        self.code = code


class HumanGateRequired(CapabilityUnavailable):
    """A human-reviewed gate must pass before this operation may run.

    Transport mapping: 422 ``human_gate_required``.
    """

    def __init__(self, message: str = "human evidence gate is required") -> None:
        super().__init__(message, code="human_gate_required")


__all__ = [
    "ApplicationConflict",
    "ApplicationError",
    "CapabilityUnavailable",
    "Forbidden",
    "HumanGateRequired",
    "InvalidRequest",
    "NotFound",
]
