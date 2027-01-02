"""B05 Python worker acceptance: real WAV I/O, audio-kernel contracts and fail-closed paths."""

from __future__ import annotations

import json
import math
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from audio_kernel.capabilities import (
    AudioCapability,
    AudioNonFiniteError,
    AudioTruncationError,
    Availability,
    CapabilityCategory,
    CapabilityNotRegistered,
    CapabilityUnavailable,
)
from audio_providers import FFmpegProvider
from audio_worker.capabilities import KNOWN_CAPABILITIES, build_registry
from audio_worker.entry import handle
from audio_worker.errors import WorkerError
from audio_worker.protocol import SCHEMA, PathGuard, ToolConfig
from audio_worker.wav import parse_container, read_waveform, write_wavefile

WORKER_ENTRY = Path(__file__).resolve().parents[3] / "workers" / "audio" / "worker.py"


def _tone(seconds: float = 0.25, rate: int = 16000, frequency: float = 440.0, amp: float = 0.5):
    frames = round(rate * seconds)
    return [amp * math.sin(2 * math.pi * frequency * index / rate) for index in range(frames)]


def _tools(tmp_path: Path) -> ToolConfig:
    assert shutil.which("ffmpeg"), "ffmpeg is required for B05 acceptance"
    assert shutil.which("ffprobe"), "ffprobe is required for B05 acceptance"
    return ToolConfig(ffmpeg="ffmpeg", ffprobe="ffprobe")


def _registry(tmp_path: Path, tools: ToolConfig | None = None):
    guard = PathGuard(tmp_path.resolve())
    return guard, build_registry(guard, tools or _tools(tmp_path), 10.0)


def _write_tone(registry, name: str = "tone.wav", samples: list[float] | None = None):
    return registry.execute(
        "audio.waveform.write",
        parameters={
            "output_uri": name,
            "sample_rate": 16000,
            "channels": 1,
            "samples": _tone() if samples is None else samples,
        },
    )


def _run_worker(payload: object, cwd: Path) -> subprocess.CompletedProcess[str]:
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run(
        [sys.executable, str(WORKER_ENTRY)],
        input=raw,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


def test_registry_exposes_audio_kernel_contract_and_real_availability(tmp_path: Path) -> None:
    _, registry = _registry(tmp_path)
    ours = {capability.capability_id: capability for capability in registry.list()}
    assert set(ours) == set(KNOWN_CAPABILITIES)
    assert all(isinstance(capability, AudioCapability) for capability in ours.values())
    assert all(capability.availability == Availability.AVAILABLE for capability in ours.values())

    existing = {
        capability.capability_id: capability for capability in FFmpegProvider().capabilities()
    }
    assert ours["media.probe"].category == existing["media.probe"].category
    assert ours["media.probe"].category == CapabilityCategory.PROBE
    assert ours["media.probe"].parameter_schema == existing["media.probe"].parameter_schema
    gain = ours["audio.effect.gain.ffmpeg"]
    assert gain.category == existing["audio.effect.gain.ffmpeg"].category
    assert gain.parameter_schema == existing["audio.effect.gain.ffmpeg"].parameter_schema
    assert ours["audio.waveform.read"].category == CapabilityCategory.DECODE
    assert ours["audio.waveform.write"].category == CapabilityCategory.TRANSFORM


def test_unknown_capability_and_missing_tools_fail_closed(tmp_path: Path) -> None:
    _, registry = _registry(tmp_path)
    with pytest.raises(CapabilityNotRegistered):
        registry.execute("audio.unknown.capability")

    missing = ToolConfig(ffmpeg="mixstudio-missing-ffmpeg", ffprobe="mixstudio-missing-ffprobe")
    _, unavailable = _registry(tmp_path, missing)
    by_id = {capability.capability_id: capability for capability in unavailable.list()}
    assert by_id["media.probe"].availability == Availability.MISSING_BINARY
    assert by_id["audio.effect.gain.ffmpeg"].availability == Availability.MISSING_BINARY
    assert by_id["audio.waveform.read"].availability == Availability.AVAILABLE
    with pytest.raises(CapabilityUnavailable):
        unavailable.execute("media.probe", source_uri="tone.wav")
    with pytest.raises(CapabilityUnavailable):
        unavailable.execute(
            "audio.effect.gain.ffmpeg",
            source_uri="tone.wav",
            parameters={"output_uri": "gain.wav", "gain_db": -6},
        )


def test_waveform_write_read_probe_and_gain_roundtrip(tmp_path: Path) -> None:
    _, registry = _registry(tmp_path)
    written = _write_tone(registry)
    assert written.artifact_uris == ("tone.wav",)
    assert written.payload["frameCount"] == 4000
    assert written.payload["sampleRate"] == 16000
    assert written.payload["channels"] == 1
    assert abs(float(written.payload["peak"]) - 0.5) < 0.01

    tone_path = tmp_path / "tone.wav"
    raw = tone_path.read_bytes()
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    assert len(raw) == 44 + 4000 * 2
    container = parse_container(tone_path)
    assert container.frame_count == 4000
    assert container.sample_rate == 16000

    read = registry.execute("audio.waveform.read", source_uri="tone.wav", parameters={"points": 8})
    before_peak = float(read.payload["peak"])
    assert abs(before_peak - 0.5) < 0.01
    assert read.payload["frameCount"] == 4000
    assert read.payload["sampleCount"] == 4000
    assert abs(float(read.payload["durationSeconds"]) - 0.25) < 0.001
    assert float(read.payload["rms"]) > 0
    peaks = read.payload["peaks"]
    assert isinstance(peaks, list) and len(peaks) == 8
    assert all(0 < peak <= before_peak + 1e-9 for peak in peaks)

    gain = registry.execute(
        "audio.effect.gain.ffmpeg",
        source_uri="tone.wav",
        parameters={"output_uri": "gain.wav", "gain_db": -6},
    )
    assert gain.artifact_uris == ("gain.wav",)
    assert gain.payload["gainDb"] == -6
    assert gain.payload["frameCount"] == 4000
    assert len(gain.measurements["outputSha256"]) == 64
    gain_path = tmp_path / "gain.wav"
    assert gain_path.is_file()
    assert gain_path.read_bytes()[:4] == b"RIFF"
    assert gain_path.stat().st_size == 44 + 4000 * 2

    after = read_waveform(gain_path, points=4)
    after_peak = float(after["peak"])
    assert 0 < after_peak < 1
    measured_db = 20 * math.log10(after_peak / before_peak)
    assert abs(measured_db + 6) <= 0.2, f"expected -6 dB within 0.2 dB, measured {measured_db}"

    probe = registry.execute("media.probe", source_uri="gain.wav")
    assert "wav" in str(probe.payload["format"])
    assert abs(float(probe.payload["durationSeconds"]) - 0.25) < 0.01
    streams = probe.payload["streams"]
    assert isinstance(streams, list) and streams
    audio = [stream for stream in streams if stream["type"] == "audio"]
    assert audio and audio[0]["codec"] == "pcm_s16le"
    assert audio[0]["sampleRate"] == 16000
    assert audio[0]["channels"] == 1


def test_path_boundaries_and_conflicts_fail_closed(tmp_path: Path) -> None:
    guard, registry = _registry(tmp_path)
    _write_tone(registry)
    original = (tmp_path / "tone.wav").read_bytes()

    bad_paths = [
        "../escape.wav",
        str(tmp_path.parent / "absolute.wav"),
        "C:\\escape.wav",
        "sub\\file.wav",
        "file:tone.wav",
        "CON.wav",
        "a/./b.wav",
        "a//b.wav",
        "a /b.wav",
        "a/b.wav.",
    ]
    for bad in bad_paths:
        with pytest.raises(WorkerError) as excinfo:
            guard.resolve_source(bad)
        assert excinfo.value.code == "PATH_OUT_OF_SCOPE", bad
    with pytest.raises(WorkerError) as excinfo:
        guard.resolve_source("missing.wav")
    assert excinfo.value.code == "NOT_FOUND"

    with pytest.raises(WorkerError) as excinfo:
        guard.resolve_output("../escape.wav")
    assert excinfo.value.code == "PATH_OUT_OF_SCOPE"
    with pytest.raises(WorkerError) as excinfo:
        guard.resolve_output("missing-dir/out.wav")
    assert excinfo.value.code == "NOT_FOUND"
    with pytest.raises(WorkerError) as excinfo:
        guard.resolve_output("tone.wav")
    assert excinfo.value.code == "CONFLICT"
    assert (tmp_path / "tone.wav").read_bytes() == original

    with pytest.raises(WorkerError) as excinfo:
        registry.execute(
            "audio.effect.gain.ffmpeg",
            source_uri="../escape.wav",
            parameters={"output_uri": "out.wav", "gain_db": -6},
        )
    assert excinfo.value.code == "PATH_OUT_OF_SCOPE"
    with pytest.raises(WorkerError) as excinfo:
        registry.execute(
            "audio.effect.gain.ffmpeg",
            source_uri="tone.wav",
            parameters={"output_uri": "tone.wav", "gain_db": -6},
        )
    assert excinfo.value.code == "CONFLICT"


def test_symlink_escape_fails_closed(tmp_path: Path) -> None:
    guard = PathGuard(tmp_path.resolve())
    outside = tmp_path.parent / f"{tmp_path.name}-outside.txt"
    outside.write_text("outside-secret", encoding="utf-8")
    try:
        link = tmp_path / "link.wav"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlink creation unavailable")
        with pytest.raises(WorkerError) as excinfo:
            guard.resolve_source("link.wav")
        assert excinfo.value.code == "PATH_OUT_OF_SCOPE"
    finally:
        outside.unlink(missing_ok=True)


def test_bad_truncated_and_non_finite_media_fail_closed(tmp_path: Path) -> None:
    _, registry = _registry(tmp_path)
    _write_tone(registry)

    garbage = tmp_path / "garbage.wav"
    garbage.write_bytes(b"not a wav file at all " * 4)
    with pytest.raises(WorkerError) as excinfo:
        read_waveform(garbage)
    assert excinfo.value.code == "INVALID_MEDIA"
    with pytest.raises(WorkerError) as excinfo:
        registry.execute("audio.waveform.read", source_uri="garbage.wav")
    assert excinfo.value.code == "INVALID_MEDIA"
    with pytest.raises(WorkerError) as excinfo:
        registry.execute("audio.effect.gain.ffmpeg", source_uri="garbage.wav",
                         parameters={"output_uri": "garbage-gain.wav", "gain_db": -6})
    assert excinfo.value.code == "PROBE_FAILED"
    assert not (tmp_path / "garbage-gain.wav").exists()

    truncated = tmp_path / "truncated.wav"
    truncated.write_bytes((tmp_path / "tone.wav").read_bytes()[:4000])
    with pytest.raises(AudioTruncationError):
        parse_container(truncated)
    with pytest.raises(AudioTruncationError):
        registry.execute("audio.waveform.read", source_uri="truncated.wav")
    with pytest.raises(AudioTruncationError):
        registry.execute(
            "audio.effect.gain.ffmpeg",
            source_uri="truncated.wav",
            parameters={"output_uri": "truncated-gain.wav", "gain_db": -6},
        )
    assert not (tmp_path / "truncated-gain.wav").exists()

    non_finite = tmp_path / "nan.wav"
    payload = struct.pack("<f", float("nan"))
    fmt = struct.pack("<HHIIHH", 3, 1, 16000, 16000 * 4, 4, 32)
    body = (
        b"WAVE"
        + b"fmt "
        + struct.pack("<I", len(fmt))
        + fmt
        + b"data"
        + struct.pack("<I", len(payload))
        + payload
    )
    non_finite.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    parse_container(non_finite)
    with pytest.raises(AudioNonFiniteError):
        read_waveform(non_finite)


def test_worker_protocol_subprocess_real_and_fail_closed(tmp_path: Path) -> None:
    base = {
        "schema": SCHEMA,
        "root": str(tmp_path.resolve()),
        "capabilityId": "audio.waveform.write",
        "parameters": {
            "output_uri": "tone.wav",
            "sample_rate": 16000,
            "channels": 1,
            "samples": _tone(),
        },
        "timeoutMs": 5000,
    }
    ok = _run_worker(base, tmp_path)
    assert ok.returncode == 0, ok.stderr
    response = json.loads(ok.stdout)
    assert response["schema"] == SCHEMA
    assert response["ok"] is True
    assert response["capabilityId"] == "audio.waveform.write"
    assert response["result"]["artifactUris"] == ["tone.wav"]
    assert (tmp_path / "tone.wav").is_file()

    unknown = _run_worker({**base, "capabilityId": "audio.unknown.capability"}, tmp_path)
    assert unknown.returncode == 2
    unknown_response = json.loads(unknown.stdout)
    assert unknown_response["ok"] is False
    assert unknown_response["error"]["code"] == "UNKNOWN_CAPABILITY"

    traversal = _run_worker(
        {
            "schema": SCHEMA,
            "root": str(tmp_path.resolve()),
            "capabilityId": "audio.waveform.read",
            "source": "../escape.wav",
        },
        tmp_path,
    )
    assert traversal.returncode == 2
    assert json.loads(traversal.stdout)["error"]["code"] == "PATH_OUT_OF_SCOPE"

    bad_schema = _run_worker({**base, "schema": "mixstudio/audio-worker/v0"}, tmp_path)
    assert bad_schema.returncode == 2
    assert json.loads(bad_schema.stdout)["error"]["code"] == "INVALID_REQUEST"

    extra_key = _run_worker({**base, "extra": True}, tmp_path)
    assert extra_key.returncode == 2
    assert json.loads(extra_key.stdout)["error"]["code"] == "INVALID_REQUEST"

    malformed = _run_worker("{not json", tmp_path)
    assert malformed.returncode == 2
    assert json.loads(malformed.stdout)["error"]["code"] == "INVALID_REQUEST"

    slow = _run_worker(
        {
            "schema": SCHEMA,
            "root": str(tmp_path.resolve()),
            "capabilityId": "audio.effect.gain.ffmpeg",
            "source": "tone.wav",
            "parameters": {"output_uri": "slow-gain.wav", "gain_db": -6},
            "timeoutMs": 1,
        },
        tmp_path,
    )
    assert slow.returncode == 3
    assert json.loads(slow.stdout)["error"]["code"] == "TIMEOUT"
    assert not (tmp_path / "slow-gain.wav").exists()

    missing_tools = _run_worker(
        {
            "schema": SCHEMA,
            "root": str(tmp_path.resolve()),
            "capabilityId": "audio.effect.gain.ffmpeg",
            "source": "tone.wav",
            "parameters": {"output_uri": "no-tool.wav", "gain_db": -6},
            "tools": {"ffmpeg": "mixstudio-missing-ffmpeg", "ffprobe": "mixstudio-missing-ffprobe"},
        },
        tmp_path,
    )
    assert missing_tools.returncode == 2
    assert json.loads(missing_tools.stdout)["error"]["code"] == "CAPABILITY_UNAVAILABLE"
    assert not (tmp_path / "no-tool.wav").exists()


def test_in_process_handle_maps_truncation_and_validation_errors(tmp_path: Path) -> None:
    stats = write_wavefile(
        tmp_path / "tone.wav", sample_rate=16000, channels=1, samples=_tone()
    )
    assert stats["frameCount"] == 4000
    truncated = tmp_path / "truncated.wav"
    truncated.write_bytes((tmp_path / "tone.wav").read_bytes()[:4000])

    code, response = handle(
        json.dumps(
            {
                "schema": SCHEMA,
                "root": str(tmp_path.resolve()),
                "capabilityId": "audio.effect.gain.ffmpeg",
                "source": "truncated.wav",
                "parameters": {"output_uri": "out.wav", "gain_db": -6},
            }
        )
    )
    assert code == 3
    assert response["ok"] is False
    assert response["error"]["code"] == "TRUNCATED"
    assert not (tmp_path / "out.wav").exists()

    code, response = handle(
        json.dumps(
            {
                "schema": SCHEMA,
                "root": str(tmp_path.resolve()),
                "capabilityId": "audio.effect.gain.ffmpeg",
                "source": "tone.wav",
                "parameters": {"output_uri": "out.wav", "gain_db": -99},
            }
        )
    )
    assert code == 2
    assert response["ok"] is False
    assert response["error"]["code"] == "INVALID_REQUEST"
    assert not (tmp_path / "out.wav").exists()
