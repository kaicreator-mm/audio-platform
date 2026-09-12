"""Application error taxonomy for the Harness registry use cases (P0-09).

The ports (``audio_harness.persistence.errors``) and the resolver/audit module
(``audio_harness.aliasing``) already define the domain failures; these are the
use-case-level conditions the read/write flows add on top (mostly "the entity
the request names does not exist"). Transport maps the whole taxonomy onto
HTTP statuses once, in the harness route module.
"""

from __future__ import annotations


class HarnessApplicationError(Exception):
    """Base class: a Harness registry use case refused the request."""

    code = "harness_error"


class HarnessEntityNotFoundError(HarnessApplicationError):
    """The package/version/alias/snapshot the request names is not in the
    registry."""

    code = "not_found"

    def __init__(self, kind: str, identifier: str) -> None:
        super().__init__(f"{kind} {identifier!r} does not exist in the harness registry")
        self.kind = kind
        self.identifier = identifier


class HarnessCompileError(HarnessApplicationError):
    """The authoring state cannot be compiled (compiler policy rejection)."""

    code = "compile_rejected"


__all__ = [
    "HarnessApplicationError",
    "HarnessCompileError",
    "HarnessEntityNotFoundError",
]
