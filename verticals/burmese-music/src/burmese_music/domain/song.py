"""Song aggregate.

Song is a MUSIC concept and therefore lives in the vertical, not in the shared
domain. It holds a pointer, not a status: "old version published while a new
one is being revised" is normal, and a single Song.status cannot express it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


@dataclass(slots=True)
class Song:
    id: str
    owner_id: str
    active_version_id: str | None = None
    title: str | None = None


class PublicationState(StrEnum):
    PRIVATE = "private"
    SHAREABLE = "shareable"
    PUBLISHED = "published"


@dataclass(slots=True)
class Publication:
    """Publication attaches to a VERSION, not to a Song."""

    version_id: str
    state: PublicationState = PublicationState.PRIVATE
