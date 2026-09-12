"""Import a completed upload into the immutable asset/version graph."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class ImportCompletedAsset:
    operator_id: str
    upload_id: str
    completed_parts: tuple[dict[str, Any], ...] = ()
    idempotency_key: str = ""

    def execute(self, service: LibraryService) -> dict[str, Any]:
        _ = self.idempotency_key  # upload identity is the durable replay key
        return dict(
            service.import_upload(
                upload_id=self.upload_id,
                completed_parts=self.completed_parts,
                operator_id=self.operator_id,
            )
        )


def import_completed_asset(
    service: LibraryService,
    *,
    operator_id: str,
    upload_id: str,
    completed_parts: tuple[dict[str, Any], ...] = (),
    idempotency_key: str = "",
) -> dict[str, Any]:
    return ImportCompletedAsset(operator_id, upload_id, completed_parts, idempotency_key).execute(
        service
    )


__all__ = ["ImportCompletedAsset", "import_completed_asset"]
