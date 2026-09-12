from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Job:
    id: str
    kind: str
    queue: str
    state: str
    idempotency_key: str
    payload_hash: str
    attempt_count: int
    max_attempts: int
    correlation_id: str
    requested_by: str
    cancel_requested: bool = False
    operation_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: str = ""
    updated_at: str = ""

    __tablename__ = "jobs"
