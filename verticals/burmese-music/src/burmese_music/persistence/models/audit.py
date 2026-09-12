from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class AuditEvent:
    id: str
    action: str
    resource_type: str
    resource_id: str
    operator_id: str | None = None
    correlation_id: str | None = None
    details: dict[str, object] = field(default_factory=dict)
    occurred_at: str = ""

    __tablename__ = "audit_events"
