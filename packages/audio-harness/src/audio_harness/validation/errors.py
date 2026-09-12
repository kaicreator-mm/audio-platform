"""Runtime error taxonomy for the structured form backend (P0-07).

Layered BENEATH the frozen contract errors, never replacing them:
``audio_harness.contracts.errors`` still owns contract violations; this module
owns the runtime/validation boundary failures an untrusted caller (a planner,
an HTTP client) can trigger:

- ``GuardViolation``       -- payload over size/depth/text limits (fail closed
                              BEFORE any decoding is attempted).
- ``SchemaUnsupportedError`` -- a ``value_schema`` uses a keyword outside the
                              closed draft-2020-12 subset this runtime implements.
- ``FormSpecInvalid``      -- a decoded FormSpec fails deep coherence checks.
- ``SubmissionRejected``   -- a submission violates the form's value schemas.
- ``IdempotencyConflict``  -- an idempotency key replayed with a different payload.
- ``PlannerOutputError``   -- planner output could not be bound to a valid form.

All of them subclass ``ValueError`` (mirroring the contract errors) so callers
can catch ``FormRuntimeError`` or plain ``ValueError`` at the boundary.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Issue:
    """One validation finding, addressed by JSON path (``$``, ``$.field[0]``)."""

    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


class FormRuntimeError(ValueError):
    """Base class for every P0-07 form runtime failure."""


class GuardViolation(FormRuntimeError):
    """A payload exceeded a size/depth/text guard. Raised BEFORE decoding."""


class SchemaUnsupportedError(FormRuntimeError):
    """A value_schema uses a keyword outside the supported JSON Schema subset.

    The subset is deliberately closed (draft-2020-12 assertions + inert
    annotations, no ``$ref`` and no combinators) so the contract surface cannot
    expand without a deliberate code change.
    """


def _render(issues: tuple[Issue, ...]) -> str:
    return "; ".join(str(issue) for issue in issues) or "invalid form data"


class _IssuesError(FormRuntimeError):
    """Shared aggregate error: carries every finding, not just the first."""

    def __init__(self, issues: object) -> None:
        if not isinstance(issues, (tuple, list)) or not all(isinstance(i, Issue) for i in issues):
            raise TypeError("issues must be a sequence of Issue records")
        self.issues: tuple[Issue, ...] = tuple(issues)
        super().__init__(_render(self.issues))


class FormSpecInvalid(_IssuesError):
    """A FormSpec decoded fine but fails deep widget/schema coherence checks."""


class SubmissionRejected(_IssuesError):
    """A submission violates the form's server-authoritative validation."""


class IdempotencyConflict(FormRuntimeError):
    """The same idempotency key was replayed with a different payload."""


class PlannerOutputError(FormRuntimeError):
    """Planner output could not be bound to a valid, constrained FormSpec."""
