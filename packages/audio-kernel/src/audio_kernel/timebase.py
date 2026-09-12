"""Model-native timebase never escapes the adapter boundary.

Most upstream models do not run at the platform's canonical rate -- structure
and separation models in this space are commonly 44.1 kHz native, while the
canonical timeline is 48 kHz. That is fine, and adapters are free to resample
internally.

What is NOT fine is a native sample index reaching the domain. It would look
identical to a canonical one, be off by ~8.8%, and nothing would catch it.

    canonical asset (48k)
          v
    adapter -- internal native rate (e.g. 44.1k)
          v
    result mapped back to canonical sample indices   <-- enforced here

Stems that a model produced internally are likewise at its native rate and must
not be registered as canonical VersionAssets without conversion.
"""

from __future__ import annotations

from fractions import Fraction

from media_core.timeline import CANONICAL_SAMPLE_RATE, SampleRange


class TimebaseEscape(RuntimeError):
    """A model-native timebase reached a boundary that requires canonical."""


def to_canonical_index(sample_index: int, native_rate: int) -> int:
    if native_rate == CANONICAL_SAMPLE_RATE:
        return sample_index
    return round(Fraction(sample_index) * CANONICAL_SAMPLE_RATE / native_rate)


def to_canonical_span(start: int, end: int, native_rate: int) -> SampleRange:
    return SampleRange(
        to_canonical_index(start, native_rate),
        to_canonical_index(end, native_rate),
        CANONICAL_SAMPLE_RATE,
    )


def assert_canonical(span: SampleRange, context: str) -> SampleRange:
    """Call at every adapter exit. Cheap, and the only thing standing between a
    native index and a silently wrong diagnosis."""
    if span.sample_rate != CANONICAL_SAMPLE_RATE:
        raise TimebaseEscape(
            f"{context}: span is at {span.sample_rate} Hz; adapters must map "
            f"results back to the canonical {CANONICAL_SAMPLE_RATE} Hz timeline"
        )
    return span


def assert_canonical_indices(indices: tuple[int, ...], context: str) -> tuple[int, ...]:
    """For bare integer positions (beats, downbeats, f0 frames).

    An int cannot declare its own rate, so the guarantee has to be asserted by
    whoever assembles the container. Field names carry the intent
    (`canonical_hop_samples`, `model_native_sample_rate`); this catches the rest.
    """
    for i in indices:
        if i < 0:
            raise TimebaseEscape(f"{context}: negative sample index {i}")
    if list(indices) != sorted(indices):
        raise TimebaseEscape(f"{context}: sample indices must be non-decreasing")
    return indices
