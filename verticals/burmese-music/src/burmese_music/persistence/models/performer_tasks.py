from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class PerformerTask:
    """A durable performer work item with an explicit rights reference."""

    id: str
    song_id: str
    performer_ref: str
    rights_evidence_ref: str
    state: str
    due_at: datetime | None
    revision: int
    created_at: datetime | str
    updated_at: datetime | str

    __tablename__ = "performer_tasks"
