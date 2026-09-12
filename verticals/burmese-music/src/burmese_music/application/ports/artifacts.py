from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol


class ArtifactRepository(Protocol):
    def get(self, artifact_id: str) -> Mapping[str, object] | None: ...
    def add(
        self, artifact: Mapping[str, object], version_links: Sequence[Mapping[str, object]]
    ) -> Mapping[str, object]: ...


__all__ = ["ArtifactRepository"]
