"""Integer-safe tick, [start,end), and project-spec boundary checks for MSR3-A02."""

from __future__ import annotations

from typing import Any

from mixstudio_ports import (
    compute_timebase,
    frame_range_to_span,
    validate_project_spec,
    validate_span,
)

MAX_SAFE = 9007199254740991
FPS25 = {"numerator": 25, "denominator": 1}


def assert_fail(verdict: dict[str, Any], detail: str | None = None) -> None:
    assert verdict["ok"] is False, verdict
    first = verdict["errors"][0]
    assert first["code"] == "INVALID_SCHEMA", verdict
    if detail is not None:
        assert first["detail"] == detail, verdict


def test_span_is_safe_integer_half_open_interval() -> None:
    assert validate_span({"start": 0, "end": 1}) == {"ok": True}
    assert validate_span({"start": MAX_SAFE - 1, "end": MAX_SAFE}) == {"ok": True}
    assert validate_span({"start": 288000, "end": 432000}) == {"ok": True}
    assert_fail(validate_span({"start": 1, "end": 1}), "span-order")
    assert_fail(validate_span({"start": 2, "end": 1}), "span-order")
    assert_fail(validate_span({"start": -1, "end": 1}), "below-min")
    assert_fail(validate_span({"start": 0, "end": MAX_SAFE + 1}), "not-safe-integer")
    assert_fail(validate_span({"start": 150.5, "end": 225}), "not-safe-integer")
    assert_fail(validate_span({"start": 150.0, "end": 225}), "not-safe-integer")


def test_adjacent_clip_spans_are_legal_and_zero_length_is_not() -> None:
    first = {"start": 0, "end": 144000}
    second = {"start": 144000, "end": 288000}
    assert validate_span(first) == {"ok": True}
    assert validate_span(second) == {"ok": True}
    assert first["end"] == second["start"]
    assert_fail(validate_span({"start": 144000, "end": 144000}), "span-order")


def test_rational_timebase_and_frame_conversion_boundaries() -> None:
    assert compute_timebase(FPS25, 48000) == {
        "ok": True,
        "value": {"timebase": 48000, "ticksPerFrame": 1920},
    }
    ntsc = compute_timebase({"numerator": 30000, "denominator": 1001}, 48000)
    assert ntsc == {"ok": True, "value": {"timebase": 240000, "ticksPerFrame": 8008}}
    assert frame_range_to_span(150, 225, FPS25, 48000) == {
        "ok": True,
        "value": {"start": 288000, "end": 432000},
    }
    assert frame_range_to_span(0, 300, FPS25, 48000) == {
        "ok": True,
        "value": {"start": 0, "end": 576000},
    }
    assert frame_range_to_span(0, 1, FPS25, 48000) == {
        "ok": True,
        "value": {"start": 0, "end": 1920},
    }
    assert frame_range_to_span(0, 30, {"numerator": 30000, "denominator": 1001}, 48000) == {
        "ok": True,
        "value": {"start": 0, "end": 240240},
    }


def test_frame_and_timebase_overflow_fail_closed() -> None:
    max_frames = MAX_SAFE // 1920
    assert frame_range_to_span(max_frames - 1, max_frames, FPS25, 48000)["ok"] is True
    assert_fail(frame_range_to_span(0, max_frames + 1, FPS25, 48000), "tick-overflow")
    assert_fail(frame_range_to_span(150.5, 225, FPS25, 48000), "not-safe-integer")
    assert_fail(frame_range_to_span(150, 150, FPS25, 48000), "span-order")
    assert_fail(frame_range_to_span(225, 150, FPS25, 48000), "span-order")
    assert_fail(frame_range_to_span(-1, 10, FPS25, 48000), "below-min")
    assert_fail(compute_timebase({"numerator": 25, "denominator": 0}, 48000), "below-min")
    assert_fail(compute_timebase({"numerator": 0, "denominator": 1}, 48000), "below-min")
    assert_fail(compute_timebase(FPS25, 0), "below-min")
    assert_fail(compute_timebase(FPS25, 48000.0), "not-safe-integer")
    assert_fail(compute_timebase({"numerator": 25.0, "denominator": 1}, 48000), "not-safe-integer")
    assert_fail(
        compute_timebase({"numerator": 25, "denominator": 1}, MAX_SAFE), "timebase-overflow"
    )


def test_audio_and_video_project_spec_boundaries() -> None:
    audio = {"mode": "audio", "sampleRate": 48000, "durationTicks": 816000, "channels": 2}
    assert validate_project_spec(audio) == {"ok": True}
    assert audio["durationTicks"] == 17 * audio["sampleRate"]
    assert audio["durationTicks"] == 816000
    assert_fail(validate_project_spec({**audio, "channels": 3}))
    assert_fail(validate_project_spec({**audio, "durationTicks": 0}))
    assert_fail(validate_project_spec({**audio, "sampleRate": 0}))
    assert_fail(validate_project_spec({**audio, "durationTicks": 816000.0}))

    video = {
        "mode": "audio-visual",
        "fps": FPS25,
        "sampleRate": 48000,
        "durationTicks": 576000,
        "width": 1920,
        "height": 1080,
    }
    assert validate_project_spec(video) == {"ok": True}
    assert_fail(validate_project_spec({**video, "durationTicks": 576001}), "frame-alignment")
    assert_fail(validate_project_spec({**video, "durationTicks": 0}))
    assert_fail(validate_project_spec({**video, "width": 0}))
    assert_fail(validate_project_spec({**video, "fps": {"numerator": 25, "denominator": 0}}))
    assert_fail(validate_project_spec({**video, "fps": {"numerator": 0, "denominator": 1}}))
