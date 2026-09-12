"""Error taxonomy for the Harness contract freeze.

One exception type per failure meaning, raised at the boundary where the
contract is violated (mirrors the small-model + dedicated-validator shape of
the Agent Skills reference implementation):

- ``ContractValidationError`` -- a value violates a frozen contract rule
  (unknown kind/authority/widget/operator, bad shape, unknown payload field).
- ``SchemaVersionError`` -- a payload declares a different schema identity
  than the record type being decoded (version skew or foreign payload).
- ``LifecycleViolation`` -- an illegal lifecycle transition.
- ``CanonicalizationError`` -- a value has no stable strict-JSON encoding, so
  it can never be hashed, compared or persisted as a contract payload.
"""

from __future__ import annotations


class ContractValidationError(ValueError):
    """A value violates the frozen Harness contract."""


class SchemaVersionError(ValueError):
    """A payload's ``schema`` identity does not match the record type."""


class LifecycleViolation(ValueError):
    """A lifecycle transition that the frozen state machine forbids."""


class CanonicalizationError(TypeError):
    """A value cannot be encoded as strict canonical JSON."""
