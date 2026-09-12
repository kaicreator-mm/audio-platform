"""Delivery package pre-check.

Highest return-on-effort item in the whole system: discovering a problem on
session day wastes the entire slot -- performer time, room, travel -- and none
of it is recoverable.

The `requires` column is not decoration. It is the proof that melody_core and
timing_core cannot sit in a late phase: this check depends on them, and this
check is phase 2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class Requirement(StrEnum):
    NONE = "none"
    MELODY_CORE = "melody_core"
    TIMING_CORE = "timing_core"
    VERSION_GRAPH = "version_graph"
    ASSETS = "assets"
    RIGHTS = "rights"


@dataclass(frozen=True, slots=True)
class Check:
    key: str
    description: str
    requires: Requirement


CHECKS: tuple[Check, ...] = (
    Check("lyrics_final", "lyrics marked final with no open suggestions", Requirement.NONE),
    Check(
        "syllable_count_matches",
        "per-line syllable count == skeleton slot count",
        Requirement.TIMING_CORE,
    ),
    Check(
        "key_in_range",
        "target key within performer's registered comfortable range",
        Requirement.MELODY_CORE,
    ),
    Check("transposed", "measured key of the backing == target key", Requirement.MELODY_CORE),
    Check(
        "guide_aligned", "guide track present, same tempo, aligned start", Requirement.MELODY_CORE
    ),
    Check(
        "backing_is_final",
        "backing version id == the one the lyrics reference",
        Requirement.VERSION_GRAPH,
    ),
    Check("assets_complete", "all delivery assets present and playable", Requirement.ASSETS),
    Check("duration_sane", "duration within tolerance of the skeleton", Requirement.NONE),
    Check("slot_confirmed", "performer slot confirmed and not expired", Requirement.NONE),
    Check(
        "clone_licence_valid", "clone licence in force and covering this use", Requirement.RIGHTS
    ),
)


@dataclass(frozen=True, slots=True)
class CheckResult:
    check: Check
    passed: bool
    detail: str | None = None
    owner: str | None = None


@dataclass(slots=True)
class PrecheckReport:
    version_id: str
    results: list[CheckResult] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return any(not r.passed for r in self.results)

    @property
    def blockers(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed]

    def summary(self) -> str:
        if not self.blocked:
            return f"{self.version_id}: clear for session"
        lines = [f"{self.version_id}: BLOCKED ({len(self.blockers)})"]
        for r in self.blockers:
            owner = f" [{r.owner}]" if r.owner else ""
            lines.append(f"  - {r.check.key}: {r.detail or r.check.description}{owner}")
        return "\n".join(lines)


def required_capabilities() -> set[Requirement]:
    return {c.requires for c in CHECKS} - {Requirement.NONE}
