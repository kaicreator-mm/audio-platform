from __future__ import annotations

import pytest
from media_core import CANONICAL_SAMPLE_RATE, RateMismatch, SampleRange


def test_sample_index_is_the_truth_seconds_are_a_view():
    r = SampleRange(2_313_600, 2_337_600)
    assert r.duration_samples == 24_000
    assert r.start_seconds == pytest.approx(48.2)
    assert r.duration_seconds == pytest.approx(0.5)


def test_from_seconds_is_explicit_and_lossy():
    r = SampleRange.from_seconds(48.2, 48.7)
    assert isinstance(r.start_sample, int)
    assert r.start_sample == 2_313_600


def test_round_trip_through_seconds_does_not_drift():
    """The whole point: repeated cut/align/merge must not move boundaries."""
    original = SampleRange(1_000_001, 2_000_003)
    current = original
    for _ in range(50):
        current = SampleRange.from_seconds(
            current.start_seconds, current.end_seconds, current.sample_rate
        )
    assert current == original


def test_combining_different_rates_is_refused():
    a = SampleRange(0, 48_000, 48_000)
    b = SampleRange(0, 44_100, 44_100)
    with pytest.raises(RateMismatch):
        a.overlaps(b)


def test_degenerate_ranges_rejected():
    with pytest.raises(ValueError):
        SampleRange(100, 100)
    with pytest.raises(ValueError):
        SampleRange(-1, 10)


def test_canonical_rate_is_fixed():
    assert SampleRange(0, 10).sample_rate == CANONICAL_SAMPLE_RATE
