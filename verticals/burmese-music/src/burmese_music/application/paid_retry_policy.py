"""Fail-closed policy for provider-backed retry decisions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PaidRetryDecision:
    allowed: bool
    code: str
    reason: str


def paid_retry_decision(
    *, provider_outcome: str, attempt_count: int, max_attempts: int
) -> PaidRetryDecision:
    """Never infer safe retryability for a paid side effect."""

    if attempt_count < 0 or max_attempts < 1:
        raise ValueError("attempt counts must be non-negative")
    if provider_outcome == "provider_outcome_unknown":
        return PaidRetryDecision(
            False, "provider_outcome_unknown", "provider side effect may exist"
        )
    if provider_outcome != "provider_rejected":
        return PaidRetryDecision(
            False, "provider_retry_not_authorized", "provider policy is not accepted"
        )
    if attempt_count >= max_attempts:
        return PaidRetryDecision(False, "retry_budget_exhausted", "retry budget is exhausted")
    return PaidRetryDecision(
        False, "human_gate_missing", "provider-owner retry policy is not enabled"
    )


__all__ = ["PaidRetryDecision", "paid_retry_decision"]
