"""Create and query performer work items without making rights decisions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class CreatePerformerTask:
    operator_id: str
    song_id: str
    performer_ref: str
    rights_evidence_ref: str
    due_at: datetime | None = None
    idempotency_key: str = ""

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            service.create_performer_task(
                operator_id=self.operator_id,
                song_id=self.song_id,
                performer_ref=self.performer_ref,
                rights_evidence_ref=self.rights_evidence_ref,
                due_at=self.due_at,
                idempotency_key=self.idempotency_key,
            )
        )


def create_performer_task(service: LibraryService, **values: Any) -> dict[str, Any]:
    return CreatePerformerTask(**values).execute(service)


__all__ = ["CreatePerformerTask", "create_performer_task"]
