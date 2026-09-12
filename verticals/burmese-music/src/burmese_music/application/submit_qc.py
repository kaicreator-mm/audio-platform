"""Submit an explicit QC observation; native-speaker evidence remains gated."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .library import LibraryService


@dataclass(frozen=True, slots=True)
class SubmitQc:
    operator_id: str
    version_id: str
    checks: Mapping[str, Any]
    idempotency_key: str = ""

    def execute(self, service: LibraryService) -> dict[str, Any]:
        return dict(
            service.submit_qc(
                operator_id=self.operator_id,
                version_id=self.version_id,
                checks=self.checks,
                idempotency_key=self.idempotency_key,
            )
        )


def submit_qc(service: LibraryService, **values: Any) -> dict[str, Any]:
    return SubmitQc(**values).execute(service)


__all__ = ["SubmitQc", "submit_qc"]
