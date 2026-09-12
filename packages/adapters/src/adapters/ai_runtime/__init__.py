"""AI Runtime seam adapters (v1.5 P0-08).

Only the deterministic in-memory fake exists today; the real AI Runtime client
lands behind the same port when its contract exists. See ``fake.py`` for the
determinism and mirror rules.
"""

from __future__ import annotations

from .fake import (
    FakeAICall,
    FakeAIExecution,
    FakeAIExecutionError,
    FakeAIExecutionResult,
    FakeAIRuntimeInvalidOutputError,
    FakeAIRuntimeTimeoutError,
    FakeAIRuntimeUnavailableError,
    FakeOperationRequest,
)

__all__ = [
    "FakeAICall",
    "FakeAIExecution",
    "FakeAIExecutionError",
    "FakeAIExecutionResult",
    "FakeAIRuntimeInvalidOutputError",
    "FakeAIRuntimeTimeoutError",
    "FakeAIRuntimeUnavailableError",
    "FakeOperationRequest",
]
