"""Phase 1: the interfaces that will actually be written next.

The previous scaffold defined Rights, Clone and Catalog in detail while the
structure/mix/fingerprint contracts -- the things phase 1 needs -- did not
exist. That priority inversion is corrected here.
"""

from __future__ import annotations

import pytest
from audio_kernel import F0Frame, F0Track, TimebaseEscape, to_canonical_span
from burmese_music.analysis import (
    SECTION_CHORUS,
    SECTION_UNLABELLED,
    StructureResult,
    StructureSegment,
    native_to_canonical_segments,
    unlabelled_result,
)
from burmese_music.fingerprint import FingerprintBuilder
from media_core import CANONICAL_SAMPLE_RATE, Measurement, SampleRange, Validity


def test_model_native_timebase_cannot_escape_the_adapter() -> None:
    """A 44.1 kHz index reaching the domain would look identical to a canonical
    one and be off by ~8.8%. Nothing else would catch it."""
    with pytest.raises(TimebaseEscape):
        StructureSegment(span=SampleRange(0, 44_100, 44_100), label=SECTION_CHORUS)


def test_native_seconds_map_onto_the_canonical_timeline() -> None:
    segs = native_to_canonical_segments([(0.0, 18.5, SECTION_CHORUS)], native_rate=44_100)
    assert segs[0].span.sample_rate == CANONICAL_SAMPLE_RATE
    assert segs[0].span.duration_seconds == pytest.approx(18.5, abs=1e-4)


def test_conversion_preserves_duration_across_rates() -> None:
    assert to_canonical_span(0, 44_100, 44_100).duration_samples == 48_000


def test_time_to_chorus_needs_labelling_not_just_boundaries() -> None:
    result = StructureResult(
        segments=(
            StructureSegment(SampleRange.from_seconds(0, 18.5), "music.section.intro", 0.9),
            StructureSegment(SampleRange.from_seconds(18.5, 50.5), "music.section.verse", 0.8),
            StructureSegment(SampleRange.from_seconds(50.5, 74.5), SECTION_CHORUS, 0.67),
        ),
        bpm=Measurement(92, Validity.DERIVED, "BPM", derived_from=("beat_tracking",)),
        canonical_downbeat_samples=(),
        producer="p",
        model_checkpoint="c",
        model_native_sample_rate=44_100,
    )
    ttc = result.time_to_chorus()
    assert ttc.value == pytest.approx(50.5)
    assert ttc.validity is Validity.DERIVED  # never VALID: a model guessed it
    assert ttc.raw_score == 0.67


def test_missing_chorus_fails_loudly_rather_than_guessing() -> None:
    result = unlabelled_result([0.0, 20.0, 45.0], bpm=92, producer="p", checkpoint="c")
    assert result.time_to_chorus().validity is Validity.FAILED


def test_unlabelled_fallback_says_ab_rather_than_guessing_chorus() -> None:
    """A confidently wrong chorus position poisons every diagnosis built on it."""
    result = unlabelled_result([0.0, 20.0, 45.0], bpm=92, producer="p", checkpoint="c")
    assert {s.label for s in result.segments} == {SECTION_UNLABELLED}


def test_segments_must_be_ordered() -> None:
    with pytest.raises(ValueError):
        StructureResult(
            segments=(
                StructureSegment(SampleRange.from_seconds(50, 60), SECTION_CHORUS),
                StructureSegment(SampleRange.from_seconds(0, 10), "music.section.intro"),
            ),
            bpm=Measurement(92, Validity.DERIVED, derived_from=("b",)),
            canonical_downbeat_samples=(),
            producer="p",
            model_checkpoint="c",
            model_native_sample_rate=44_100,
        )


def test_fingerprint_builder_records_its_own_extractors() -> None:
    fp = (
        FingerprintBuilder("audio-hash", "canonical_v1")
        .add("mix", {"lufs": Measurement(-11.2, Validity.VALID, "LUFS")}, extractor="loudness@1.0")
        .add(
            "structure",
            {
                "time_to_chorus": Measurement(
                    50.5, Validity.DERIVED, "s", derived_from=("structure",)
                )
            },
            extractor="structure@1.1",
            weight_hash="sha256:abc",
        )
        .build(config_hash="cfg")
    )
    assert fp.provenance.extractor_for("structure.time_to_chorus") == "structure@1.1"
    assert fp.provenance.extractor_for("mix.lufs") == "loudness@1.0"
    assert fp.provenance.metric_weight_hashes["structure.time_to_chorus"] == "sha256:abc"
    assert fp.layer("mix")["lufs"].validity is Validity.VALID


def test_fingerprint_provenance_is_deeply_frozen() -> None:
    fp = (
        FingerprintBuilder("h", "canonical_v1")
        .add("mix", {"lufs": Measurement(-11.2, Validity.VALID)}, extractor="x")
        .build()
    )
    with pytest.raises(TypeError):
        fp.provenance.metric_extractors["mix.lufs"] = "tampered"


def test_f0_track_positions_are_canonical_and_ordered() -> None:
    track = F0Track(
        frames=(F0Frame(0, 220.0, 0.9), F0Frame(480, 221.0, 0.9)),
        canonical_hop_samples=480,
        producer="p",
        model_checkpoint="c",
        model_native_sample_rate=44_100,
    )
    assert track.canonical_hop_samples == 480
    with pytest.raises(TimebaseEscape):
        F0Track(
            frames=(F0Frame(480, 220.0, 0.9), F0Frame(0, 221.0, 0.9)),
            canonical_hop_samples=480,
            producer="p",
            model_checkpoint="c",
            model_native_sample_rate=44_100,
        )
