"""Timed slot sequence.

Named neutrally on purpose: it is a sequence of timed slots carrying
constraints. Music puts pitch and (later) tone in `constraints`.

Timing is integer samples. Musical clock values are a VIEW.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from media_core.measurement import Validity
from media_core.timeline import SampleRange


@dataclass(frozen=True, slots=True)
class Slot:
    index: int
    span: SampleRange
    constraints: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class MusicalClock:
    bpm: float
    key: str | None = None
    downbeat_samples: tuple[int, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class Skeleton:
    id: str
    span: SampleRange
    slots: tuple[Slot, ...]
    clock: MusicalClock | None = None
    validity: Validity = Validity.DERIVED

    @property
    def slot_count(self) -> int:
        return len(self.slots)

    def __post_init__(self) -> None:
        for s in self.slots:
            if not self.span.contains(s.span):
                raise ValueError(f"slot {s.index} lies outside the skeleton span")
