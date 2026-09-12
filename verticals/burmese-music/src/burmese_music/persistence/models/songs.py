from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Song:
    id: str
    title: str
    status: str = "draft"
    revision: int = 0
    active_version_id: str | None = None
    created_by: str = ""
    created_at: str = ""
    updated_at: str = ""

    __tablename__ = "songs"
