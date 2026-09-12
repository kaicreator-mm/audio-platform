"""Create-song application command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import ApplicationConflict, LibraryService


@dataclass(frozen=True, slots=True)
class CreateSong:
    operator_id: str
    title: str
    idempotency_key: str

    def execute(self, service: LibraryService) -> dict[str, Any]:
        if not self.title.strip() or len(self.title.strip()) > 300:
            raise ApplicationConflict(
                "title must be 1 through 300 characters", code="invalid_title"
            )
        return dict(
            service.create_song(
                self.title,
                self.operator_id,
                idempotency_key=self.idempotency_key,
            )
        )


def create_song(
    service: LibraryService, *, operator_id: str, title: str, idempotency_key: str
) -> dict[str, Any]:
    return CreateSong(operator_id, title, idempotency_key).execute(service)


__all__ = ["CreateSong", "create_song"]
