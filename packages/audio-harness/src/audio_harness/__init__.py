"""Framework-neutral Music & Audio Domain Harness contracts (v1.5 P0-02 freeze).

This bounded context depends on no workspace package and no third-party
framework. `audio_harness.contracts` is the frozen surface downstream v1.5
tasks (P0-03..P0-14) build against; see ``docs/contracts/harness-contracts.md``
and ADR-0033 for the freeze policy.
"""

from __future__ import annotations

from . import contracts

__all__ = ["contracts"]
