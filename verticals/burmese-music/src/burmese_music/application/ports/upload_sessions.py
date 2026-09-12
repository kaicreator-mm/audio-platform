from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol


class UploadSessionRepository(Protocol):
    def get(self, upload_id: str) -> Mapping[str, object] | None: ...
    def add(self, session: Mapping[str, object]) -> Mapping[str, object]: ...
    def transition(
        self,
        upload_id: str,
        expected_state: str,
        next_state: str,
        expected_revision: int,
        patch: Mapping[str, object] | None = None,
    ) -> Mapping[str, object]: ...


__all__ = ["UploadSessionRepository"]
