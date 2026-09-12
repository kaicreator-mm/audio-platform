"""Structure analysis -- phase 1.

This is a MUSIC capability and lives in the vertical under its own name. We do
not disguise it as a generic segmenter to satisfy a naming rule.

Two tasks, not one:

  * boundary detection -- where does something change
  * section labelling  -- what is this section

An earlier estimate ("self-similarity matrix plus novelty, about a hundred
lines") covered only the first. `time_to_chorus`, which the product actually
diagnoses, depends on the second. So the adapter is expected to supply both, and
labelling carries its own score because it is the weaker of the two.

The reference implementation is an all-in-one structure analyser. Which build --
the original or a repackaged inference-only fork -- is a phase-1 parity spike,
not a design-time pin (ADR-0006). Deployment cleanliness weighs unusually
heavily for a two-person team.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from audio_kernel import ProviderBinding, assert_canonical, assert_canonical_indices
from media_core import CANONICAL_SAMPLE_RATE, Measurement, SampleRange, Validity, declare

# Section vocabulary. Open and namespaced -- core knows none of these words.
SECTION_START = declare("music.section.start")
SECTION_INTRO = declare("music.section.intro")
SECTION_VERSE = declare("music.section.verse")
SECTION_CHORUS = declare("music.section.chorus")
SECTION_BRIDGE = declare("music.section.bridge")
SECTION_INST = declare("music.section.inst")
SECTION_SOLO = declare("music.section.solo")
SECTION_BREAK = declare("music.section.break")
SECTION_OUTRO = declare("music.section.outro")
SECTION_END = declare("music.section.end")
SECTION_UNLABELLED = declare("music.section.unlabelled")

ARTIFACT_STRUCTURE = declare("music.artifact.structure")


@dataclass(frozen=True, slots=True)
class StructureSegment:
    span: SampleRange
    label: str
    # Model-internal. Becomes a calibrated confidence only after the Burmese
    # eval set exists -- the training set for these models is Western pop, so
    # label accuracy on Burmese material is an open question (ADR-0004).
    raw_score: float | None = None

    def __post_init__(self) -> None:
        assert_canonical(self.span, f"StructureSegment({self.label})")


@dataclass(frozen=True, slots=True)
class StructureResult:
    """Everything the adapter returns, already on the canonical timeline."""

    segments: tuple[StructureSegment, ...]
    bpm: Measurement
    canonical_downbeat_samples: tuple[int, ...]
    producer: str
    model_checkpoint: str
    model_native_sample_rate: int
    canonical_beat_samples: tuple[int, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        for s in self.segments:
            assert_canonical(s.span, "StructureResult")
        assert_canonical_indices(self.canonical_downbeat_samples, "downbeats")
        assert_canonical_indices(self.canonical_beat_samples, "beats")
        ordered = sorted(self.segments, key=lambda s: s.span.start_sample)
        if list(self.segments) != ordered:
            raise ValueError("segments must be ordered by start")

    # -- product-level queries -------------------------------------------

    def first(self, label: str) -> StructureSegment | None:
        return next((s for s in self.segments if s.label == label), None)

    def time_to_chorus(self) -> Measurement:
        """The metric that makes labelling, not just boundary detection,
        a requirement."""
        seg = self.first(SECTION_CHORUS)
        if seg is None:
            return Measurement(value=None, validity=Validity.FAILED, unit="s")
        return Measurement(
            value=seg.span.start_seconds,
            unit="s",
            validity=Validity.DERIVED,
            raw_score=seg.raw_score,
            derived_from=("structure",),
        )

    def section_proportions(self) -> dict[str, float]:
        total = sum(s.span.duration_samples for s in self.segments) or 1
        out: dict[str, float] = {}
        for s in self.segments:
            out[s.label] = out.get(s.label, 0.0) + s.span.duration_samples / total
        return out


class StructureAnalyzer(Protocol):
    """Adapter contract.

    Implementations may run at any native rate internally, but every span in the
    returned StructureResult must already be canonical -- enforced by the
    dataclass, so an adapter that forgets fails loudly at construction rather
    than producing plausible, wrong numbers downstream.
    """

    def analyse(self, canonical_uri: str, binding: ProviderBinding) -> StructureResult: ...


def native_to_canonical_segments(
    raw: list[tuple[float, float, str]], native_rate: int
) -> tuple[StructureSegment, ...]:
    """Helper for adapters whose model reports seconds at its own rate."""
    from audio_kernel import to_canonical_span

    return tuple(
        StructureSegment(
            span=to_canonical_span(
                round(start * native_rate), round(end * native_rate), native_rate
            ),
            label=label,
        )
        for start, end, label in raw
    )


def unlabelled_result(
    boundaries_seconds: list[float], bpm: float, producer: str, checkpoint: str
) -> StructureResult:
    """Fallback when boundary detection succeeds but labelling does not.

    Better to say A/B/A/C than to guess 'chorus' -- a confidently wrong chorus
    position poisons every diagnosis built on it.
    """
    segs = []
    for a, b in zip(boundaries_seconds, boundaries_seconds[1:], strict=False):
        segs.append(
            StructureSegment(
                span=SampleRange.from_seconds(a, b, CANONICAL_SAMPLE_RATE),
                label=SECTION_UNLABELLED,
            )
        )
    return StructureResult(
        segments=tuple(segs),
        bpm=Measurement(
            value=bpm, unit="BPM", validity=Validity.DERIVED, derived_from=("beat_tracking",)
        ),
        canonical_downbeat_samples=(),
        producer=producer,
        model_checkpoint=checkpoint,
        model_native_sample_rate=CANONICAL_SAMPLE_RATE,
    )
