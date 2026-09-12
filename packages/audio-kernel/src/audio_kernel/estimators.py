"""Pitch and alignment: interfaces only; implementations chosen by benchmark.

What this project analyses is sung voice, not arbitrary monophonic instruments,
so the strongest checkpoint is an empirical question answered in /eval.

F0 tracking and note transcription are different problems -- do not let one
model carry both.

All returned spans are canonical (see timebase).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from media_core.timeline import CANONICAL_SAMPLE_RATE, SampleRange

from .registry import ProfileRegistry, ProviderBinding
from .timebase import assert_canonical, assert_canonical_indices

f0_registry: ProfileRegistry[F0Estimator] = ProfileRegistry("f0")
alignment_registry: ProfileRegistry[AlignmentProvider] = ProfileRegistry("alignment")


@dataclass(frozen=True, slots=True)
class F0Frame:
    sample_index: int  # canonical timeline
    hz: float
    periodicity: float  # model-internal; NOT a calibrated confidence

    def __post_init__(self) -> None:
        if self.sample_index < 0:
            raise ValueError("sample_index must be non-negative")


@dataclass(frozen=True, slots=True)
class F0Track:
    frames: tuple[F0Frame, ...]
    canonical_hop_samples: int
    producer: str
    model_checkpoint: str
    model_native_sample_rate: int = CANONICAL_SAMPLE_RATE

    def __post_init__(self) -> None:
        if self.canonical_hop_samples <= 0:
            raise ValueError("canonical_hop_samples must be positive")
        if self.model_native_sample_rate <= 0:
            raise ValueError("model_native_sample_rate must be positive")
        assert_canonical_indices(
            tuple(frame.sample_index for frame in self.frames),
            "F0Track.frames",
        )


@dataclass(frozen=True, slots=True)
class AlignedUnit:
    """One text unit pinned to the timeline. Deliberately not called a syllable."""

    text: str
    span: SampleRange
    score: float | None = None

    def __post_init__(self) -> None:
        assert_canonical(self.span, f"AlignedUnit({self.text!r})")


class F0Estimator(Protocol):
    def estimate(self, canonical_uri: str, binding: ProviderBinding) -> F0Track: ...


class AlignmentProvider(Protocol):
    def align(
        self, canonical_uri: str, text: str, binding: ProviderBinding
    ) -> Sequence[AlignedUnit]: ...
