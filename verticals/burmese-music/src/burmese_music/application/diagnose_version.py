"""Version diagnosis command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class DiagnoseVersion:
    operator_id: str
    version_id: str
    policy_id: str

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(service.diagnose(self.version_id, self.policy_id))


def diagnose_version(service: LibraryService, **values: Any) -> dict[str, Any]:
    return DiagnoseVersion(**values).execute(service)


__all__ = ["DiagnoseVersion", "diagnose_version"]
