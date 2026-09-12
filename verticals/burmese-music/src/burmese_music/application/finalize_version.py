"""Finalize an immutable version lifecycle."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class FinalizeVersion:
    operator_id: str
    version_id: str
    expected_state: str = "draft"

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(service.finalize_version(self.version_id, self.expected_state))


def finalize_version(service: LibraryService, **values: Any) -> dict[str, Any]:
    return FinalizeVersion(**values).execute(service)


__all__ = ["FinalizeVersion", "finalize_version"]
