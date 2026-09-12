"""Canonical timeline.

INVARIANT (ADR-0002): the truth of a timeline is an integer sample index at a
known sample rate. Seconds are a *view* used for exchange (cross-asset, API,
human display). Musical beats and SMPTE timecode are further views built on
top of seconds, and live in the verticals -- not here.

Rationale: editing, crossfading, alignment and merging ultimately operate on
integer frames. Float seconds accumulate boundary drift across
cut -> resample -> align -> split -> merge chains.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

# The single canonical rate for the platform. Everything analysed or processed
# is resampled to this before it enters the kernel. Changing this is a
# migration, not a config flag.
CANONICAL_SAMPLE_RATE = 48_000


class RateMismatch(ValueError):
    """Raised when two ranges at different sample rates are combined."""


@dataclass(frozen=True, slots=True)
class SampleRange:
    """A half-open interval [start_sample, end_sample) at a given rate."""

    start_sample: int
    end_sample: int
    sample_rate: int = CANONICAL_SAMPLE_RATE

    def __post_init__(self) -> None:
        if self.sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        if self.start_sample < 0:
            raise ValueError("start_sample must be non-negative")
        if self.end_sample <= self.start_sample:
            raise ValueError("end_sample must be greater than start_sample")

    # -- views -------------------------------------------------------------

    @property
    def duration_samples(self) -> int:
        return self.end_sample - self.start_sample

    @property
    def start_seconds(self) -> float:
        return self.start_sample / self.sample_rate

    @property
    def end_seconds(self) -> float:
        return self.end_sample / self.sample_rate

    @property
    def duration_seconds(self) -> float:
        return self.duration_samples / self.sample_rate

    def to_exchange(self) -> dict:
        """Seconds form, for APIs and cross-system exchange."""
        return {
            "start_seconds": self.start_seconds,
            "end_seconds": self.end_seconds,
            "sample_rate": self.sample_rate,
        }

    # -- construction ------------------------------------------------------

    @classmethod
    def from_seconds(
        cls,
        start_seconds: float,
        end_seconds: float,
        sample_rate: int = CANONICAL_SAMPLE_RATE,
    ) -> SampleRange:
        """Explicit, lossy conversion. Never implicit -- callers should see it."""
        return cls(
            start_sample=round(Fraction(start_seconds) * sample_rate),
            end_sample=round(Fraction(end_seconds) * sample_rate),
            sample_rate=sample_rate,
        )

    # -- algebra -----------------------------------------------------------

    def _check(self, other: SampleRange) -> None:
        if self.sample_rate != other.sample_rate:
            raise RateMismatch(
                f"cannot combine ranges at {self.sample_rate} and "
                f"{other.sample_rate}; resample to canonical rate first"
            )

    def overlaps(self, other: SampleRange) -> bool:
        self._check(other)
        return self.start_sample < other.end_sample and other.start_sample < self.end_sample

    def contains(self, other: SampleRange) -> bool:
        self._check(other)
        return self.start_sample <= other.start_sample and other.end_sample <= self.end_sample

    def shifted(self, delta_samples: int) -> SampleRange:
        return SampleRange(
            self.start_sample + delta_samples,
            self.end_sample + delta_samples,
            self.sample_rate,
        )
