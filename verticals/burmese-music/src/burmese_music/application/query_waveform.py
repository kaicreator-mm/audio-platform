"""Downsampled canonical-frame waveform query."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class QueryWaveform:
    operator_id: str
    asset_id: str
    max_points: int = 2000

    def execute(self, service: LibraryService) -> dict[str, Any]:
        if not 32 <= self.max_points <= 4000:
            raise ValueError("max_points must be between 32 and 4000")
        return dict(service.waveform(self.asset_id, self.max_points))


def query_waveform(service: LibraryService, **values: Any) -> dict[str, Any]:
    return QueryWaveform(**values).execute(service)


__all__ = ["QueryWaveform", "query_waveform"]
