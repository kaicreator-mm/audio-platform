from __future__ import annotations

import math
import shutil
import struct
import wave
from pathlib import Path

import pytest

from audio_kernel.capabilities import Availability, CapabilityUnavailable
from audio_providers import PedalboardProvider, default_registry


def _tone(path: Path, *, rate: int = 48000, seconds: float = 2.0, frequency: float = 440.0) -> Path:
    frames = int(rate * seconds)
    amplitude = 0.1
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        for index in range(frames):
            value = int(32767 * amplitude * math.sin(2 * math.pi * frequency * index / rate))
            handle.writeframesraw(struct.pack("<hh", value, value))
    return path


def _available(registry, capability_id: str) -> bool:
    return registry.describe(capability_id).availability == Availability.AVAILABLE


def test_default_registry_is_safe_and_reports_model_license_boundaries() -> None:
    registry = default_registry()
    ids = {item.capability_id for item in registry.list()}
    assert "media.probe" in ids
    assert "audio.analysis.signal" in ids
    assert "audio.pitch.pyin" in ids
    assert "audio.resample.soxr" in ids
    assert "audio.repair.spectral_gate" in ids
    assert "audio.separation.demucs" in ids
    assert registry.describe("audio.separation.demucs").availability in {
        Availability.REQUIRES_MODEL,
        Availability.MISSING_DEPENDENCY,
    }
    assert registry.describe("audio.analysis.essentia").availability == Availability.LICENSE_GATED
    # GPL Pedalboard is deliberately not enabled by the default catalogue.
    assert "audio.effect.gain" not in ids


def test_unavailable_capability_fails_closed() -> None:
    registry = default_registry()
    cap = registry.describe("audio.analysis.essentia")
    assert cap.availability == Availability.LICENSE_GATED
    with pytest.raises(CapabilityUnavailable):
        registry.execute("audio.analysis.essentia")


def test_parameter_schema_rejects_missing_required_field(tmp_path: Path) -> None:
    registry = default_registry()
    source = _tone(tmp_path / "tone.wav")
    if not _available(registry, "audio.resample.soxr"):
        pytest.skip("soxr scientific stack unavailable")
    with pytest.raises(ValueError, match="output_uri"):
        registry.execute(
            "audio.resample.soxr",
            source_uri=str(source),
            parameters={"output_rate": 24000},
        )


def test_ffmpeg_probe_loudness_and_effects(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")
    registry = default_registry()
    source = _tone(tmp_path / "tone.wav")
    probe = registry.execute("media.probe", source_uri=str(source))
    assert probe.payload["streams"]
    loudness = registry.execute("audio.loudness.ebur128", source_uri=str(source))
    assert math.isfinite(float(loudness.measurements["integrated_lufs"]))
    assert math.isfinite(float(loudness.measurements["true_peak_dbtp"]))

    rendered = tmp_path / "gain.wav"
    result = registry.execute(
        "audio.effect.gain.ffmpeg",
        source_uri=str(source),
        parameters={"output_uri": str(rendered), "gain_db": -3.0},
    )
    assert rendered.is_file() and rendered.stat().st_size > 44
    assert result.artifact_uris == (str(rendered),)


@pytest.mark.parametrize(
    "capability_id",
    [
        "audio.pcm.info",
        "audio.array.numpy",
        "audio.analysis.signal",
        "audio.analysis.spectral",
        "audio.analysis.rhythm",
        "audio.loudness.pyloudnorm",
        "audio.pitch.pyin",
    ],
)
def test_scientific_analysis_capabilities(tmp_path: Path, capability_id: str) -> None:
    registry = default_registry()
    if not _available(registry, capability_id):
        pytest.skip(f"{capability_id} unavailable")
    source = _tone(tmp_path / "tone.wav", seconds=1.25)
    result = registry.execute(capability_id, source_uri=str(source))
    assert result.payload
    if capability_id == "audio.pitch.pyin":
        assert result.payload["voiced_frames"] > 0
        assert 400 <= float(result.payload["f0_hz_median"]) <= 480


def test_soxr_and_torchaudio_resampling_when_available(tmp_path: Path) -> None:
    registry = default_registry()
    source = _tone(tmp_path / "tone.wav", rate=48000, seconds=0.5)
    if _available(registry, "audio.resample.soxr"):
        output = tmp_path / "soxr.wav"
        result = registry.execute(
            "audio.resample.soxr",
            source_uri=str(source),
            parameters={"output_uri": str(output), "output_rate": 24000, "input_rate": 48000},
        )
        assert output.is_file()
        assert result.payload["output_rate"] == 24000
    if _available(registry, "audio.resample.torchaudio"):
        output = tmp_path / "torchaudio.wav"
        result = registry.execute(
            "audio.resample.torchaudio",
            source_uri=str(source),
            parameters={"output_uri": str(output), "output_rate": 32000},
        )
        assert output.is_file()
        assert result.payload["output_rate"] == 32000


def test_noisereduce_transform_when_available(tmp_path: Path) -> None:
    registry = default_registry()
    if not _available(registry, "audio.repair.spectral_gate"):
        pytest.skip("noisereduce unavailable")
    source = _tone(tmp_path / "tone.wav", seconds=0.35)
    output = tmp_path / "denoised.wav"
    result = registry.execute(
        "audio.repair.spectral_gate",
        source_uri=str(source),
        parameters={"output_uri": str(output), "prop_decrease": 0.25},
    )
    assert output.is_file()
    assert result.artifact_uris == (str(output),)


def test_pedalboard_is_explicitly_license_gated_but_adapter_is_executable_when_opted_in(
    tmp_path: Path,
) -> None:
    provider = PedalboardProvider()
    assert all(item.availability == Availability.LICENSE_GATED for item in provider.capabilities())

    accepted = PedalboardProvider(license_accepted=True)
    caps = accepted.capabilities()
    if not caps or caps[0].availability != Availability.AVAILABLE:
        pytest.skip("pedalboard not installed")
    source = _tone(tmp_path / "tone.wav", seconds=0.2)
    output = tmp_path / "gain-pedalboard.wav"
    result = accepted.execute(
        "audio.effect.gain",
        source_uri=str(source),
        parameters={"output_uri": str(output), "gain_db": -6.0},
    )
    assert output.is_file()
    assert result.artifact_uris == (str(output),)


def test_pyloudnorm_short_clip_returns_explicit_unknown_instead_of_raising(tmp_path: Path) -> None:
    registry = default_registry()
    if not _available(registry, "audio.loudness.pyloudnorm"):
        pytest.skip("pyloudnorm unavailable")
    source = _tone(tmp_path / "short.wav", seconds=0.1)
    result = registry.execute("audio.loudness.pyloudnorm", source_uri=str(source))
    assert result.payload["integrated_lufs"] is None
    assert result.payload["loudness_range_lu"] is None
