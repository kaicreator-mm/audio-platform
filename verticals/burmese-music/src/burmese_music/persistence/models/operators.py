from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Operator:
    id: str
    handle: str
    display_name: str
    role: str
    disabled: bool = False
    revision: int = 0
    created_at: str = ""
    updated_at: str = ""

    __tablename__ = "operators"
