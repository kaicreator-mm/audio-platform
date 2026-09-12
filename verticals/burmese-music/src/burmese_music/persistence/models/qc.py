from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class QcResult:
    """An explicitly submitted QC observation; values are never inferred."""

    id: str
    version_id: str
    checks: dict[str, Any]
    submitted_by: str
    created_at: datetime | str

    __tablename__ = "qc_results"
