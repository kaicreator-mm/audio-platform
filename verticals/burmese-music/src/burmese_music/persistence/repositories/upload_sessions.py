from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class UploadSessionRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, upload_id: str) -> Mapping[str, Any] | None:
        return self.store.get_upload_session(upload_id)

    def add(self, session: Mapping[str, Any]) -> Mapping[str, Any]:
        return self.store.create_upload_session(**dict(session))

    def transition(
        self,
        upload_id: str,
        expected_state: str,
        next_state: str,
        expected_revision: int,
        patch: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        current = self.get(upload_id)
        if current is None:
            raise KeyError(upload_id)
        if (
            current.get("state") != expected_state
            or int(current.get("revision", 0)) != expected_revision
        ):
            raise RuntimeError("state_conflict")
        values = dict(patch or {})
        if next_state == "completed":
            self.store.mark_upload_complete(upload_id, values.get("completed_parts"))
        elif next_state == "imported":
            self.store.mark_upload_imported(upload_id, str(values["asset_id"]))
        elif next_state == "expired":
            self.store.mark_upload_expired(upload_id)
        else:
            self.store.record_upload_part(upload_id, values.get("part", {}))
        return self.get(upload_id) or {}


__all__ = ["UploadSessionRepository"]
