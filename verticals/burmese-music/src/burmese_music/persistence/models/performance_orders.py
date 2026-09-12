from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class PerformanceOrder:
    """A durable recording order for a track version.

    Assignments are stored as JSON because the segment shape is deliberately
    transport-neutral and may evolve without changing the order identity.
    Synthetic assignments are never inferred from a recommendation; callers
    must provide an explicit source and any required licence reference.
    """

    id: str
    version_id: str
    performer_task_id: str | None
    state: str
    assignments: tuple[dict[str, object], ...]
    clone_licence_id: str | None
    revision: int
    created_by: str
    created_at: datetime | str
    updated_at: datetime | str

    __tablename__ = "performance_orders"


__all__ = ["PerformanceOrder"]
