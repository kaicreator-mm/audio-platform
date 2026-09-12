"""Versions: content-immutable identity, mutable lifecycle held separately.

Note what is NOT here, and why:

  * no `production_status` -- analysis is an Activity producing no version, and
    a version can be structure-analysed but not f0-analysed. Completeness is
    expressed by artifact presence.
  * no `fingerprint_id` -- a version accumulates artifacts as schemas evolve.
  * no `parent_version_id` AND no `source_operation_id` -- lineage has exactly
    one source of truth, the operation graph. A back-pointer on the version
    would let code construct a state where version.source says op1 while op2
    claims to have produced it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .assets import VersionAsset


@dataclass(frozen=True, slots=True)
class TrackVersion:
    """Immutable content identity. Lineage is read from the graph, not from here."""

    id: str
    work_id: str
    assets: tuple[VersionAsset, ...] = field(default_factory=tuple)

    def asset_for(self, role: str) -> VersionAsset | None:
        return next((a for a in self.assets if a.role == role), None)

    def has_role(self, role: str) -> bool:
        return self.asset_for(role) is not None


class LifecycleState(StrEnum):
    DRAFT = "draft"
    FINAL = "final"


@dataclass(slots=True)
class VersionLifecycle:
    version_id: str
    state: LifecycleState = LifecycleState.DRAFT


@dataclass(slots=True)
class UserVersionPreference:
    version_id: str
    user_id: str
    starred: bool = False
