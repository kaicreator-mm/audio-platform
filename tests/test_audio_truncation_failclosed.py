"""LOCAL-07 fail-open closure: truncated audio must fail closed with typed errors.

Third-party readers (libsndfile, scipy.io.wavfile, ffmpeg) accept a truncated
WAV (header declares more bytes than present) and return partial data instead
of raising. Provider wrappers must reject such input with an actionable typed
error while still loading every valid supported format (WAV/FLAC/MP3/OGG) —
the anti-false-positive guard for lossy formats whose header frame counts are
decoder estimates.
"""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

import pytest
from audio_kernel.capabilities import AudioTruncationError, Availability
from audio_providers import default_registry

SAMPLE_RATE = 44100
SECONDS = 1.0
EXPECTED_FRAMES = int(SAMPLE_RATE * SECONDS)

# Every capability whose reader path accepted a truncated WAV before the fix.
READER_CAPABILITY_IDS = [
    "audio.pcm.info",
    "audio.array.numpy",
    "audio.analysis.signal",
    "audio.analysis.spectral",
    "audio.analysis.rhythm",
    "audio.loudness.pyloudnorm",
    "audio.pitch.pyin",
    "audio.resample.soxr",
    "audio.resample.torchaudio",
    "audio.repair.spectral_gate",
]

# Transforms write artifacts and need an output_uri parameter.
_OUTPUT_PARAMS = {
    "audio.resample.soxr": {"output_uri": "{out}", "output_rate": 22050},
    "audio.resample.torchaudio": {"output_uri": "{out}", "output_rate": 22050},
    "audio.repair.spectral_gate": {"output_uri": "{out}"},
}


def _available(registry, capability_id: str) -> bool:
    return registry.describe(capability_id).availability == Availability.AVAILABLE


def _tone(path: Path, *, rate: int = SAMPLE_RATE, seconds: float = SECONDS) -> Path:
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        for index in range(frames):
            value = int(32767 * 0.4 * math.sin(2 * math.pi * 440.0 * index / rate))
            handle.writeframesraw(struct.pack("<h", value))
    return path


def _truncated(path: Path, keep_fraction: float = 0.5) -> Path:
    raw = path.read_bytes()
    target = path.with_name(f"truncated-{path.name}")
    target.write_bytes(raw[: int(len(raw) * keep_fraction)])
    return target


def _cut_bytes(path: Path, drop: int) -> Path:
    raw = path.read_bytes()
    target = path.with_name(f"truncated-{path.name}")
    target.write_bytes(raw[: len(raw) - drop])
    return target


def _encode_with_ffmpeg(source: Path, target: Path, *, codec_args: list[str]) -> Path:
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg unavailable")
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            *codec_args,
            str(target),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        pytest.skip(f"ffmpeg cannot encode {target.suffix}: {proc.stderr.strip()[:120]}")
    return target


def _requires_soundfile(registry) -> None:
    if not _available(registry, "audio.pcm.info"):
        pytest.skip("soundfile scientific stack unavailable")


def _requires_readable(registry, path: Path) -> None:
    """Skip when libsndfile lacks the decoder for this container."""
    import soundfile as sf

    try:
        sf.info(str(path))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"libsndfile cannot read {path.suffix}: {type(exc).__name__}")


@pytest.mark.parametrize("capability_id", READER_CAPABILITY_IDS)
def test_truncated_wav_fails_closed_for_every_reader_path(
    tmp_path: Path, capability_id: str
) -> None:
    registry = default_registry()
    if not _available(registry, capability_id):
        pytest.skip(f"{capability_id} unavailable")
    source = _truncated(_tone(tmp_path / "tone.wav"))
    params = {
        key: value.format(out=tmp_path / "out.wav") if isinstance(value, str) else value
        for key, value in _OUTPUT_PARAMS.get(capability_id, {}).items()
    }
    with pytest.raises(AudioTruncationError, match="truncated"):
        registry.execute(capability_id, source_uri=str(source), parameters=params)


def test_truncated_wav_error_reports_observed_and_declared(tmp_path: Path) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    source = _truncated(_tone(tmp_path / "tone.wav"))
    with pytest.raises(AudioTruncationError) as excinfo:
        registry.execute("audio.pcm.info", source_uri=str(source))
    message = str(excinfo.value)
    assert "declares" in message
    assert "bytes are present" in message
    assert str(source) in message


@pytest.mark.parametrize(
    "suffix,codec_args",
    [
        ("wav", []),
        ("flac", []),
        ("mp3", ["-c:a", "libmp3lame", "-b:a", "128k"]),
        ("ogg", ["-c:a", "libvorbis", "-q:a", "4"]),
    ],
)
def test_valid_files_of_every_supported_format_still_load(
    tmp_path: Path, suffix: str, codec_args: list[str]
) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    source = _tone(tmp_path / f"tone.{suffix}")
    if codec_args:
        _encode_with_ffmpeg(_tone(tmp_path / "tone.wav"), source, codec_args=codec_args)
    _requires_readable(registry, source)
    probe = registry.execute("audio.pcm.info", source_uri=str(source))
    assert int(probe.payload["frames"]) == EXPECTED_FRAMES
    decoded = registry.execute("audio.array.numpy", source_uri=str(source))
    assert int(decoded.payload["frames"]) == EXPECTED_FRAMES


def test_valid_lossy_file_survives_resample_and_repair_read_path(tmp_path: Path) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    source = _encode_with_ffmpeg(
        _tone(tmp_path / "tone.wav"),
        tmp_path / "tone.mp3",
        codec_args=["-c:a", "libmp3lame", "-b:a", "128k"],
    )
    _requires_readable(registry, source)
    if _available(registry, "audio.resample.soxr"):
        output = tmp_path / "resampled.wav"
        result = registry.execute(
            "audio.resample.soxr",
            source_uri=str(source),
            parameters={"output_uri": str(output), "output_rate": 22050},
        )
        assert output.is_file()
        assert int(result.payload["output_rate"]) == 22050
    else:
        pytest.skip("soxr unavailable")


def test_truncated_mp3_fails_closed_on_decoded_read(tmp_path: Path) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    valid = _encode_with_ffmpeg(
        _tone(tmp_path / "tone.wav"),
        tmp_path / "tone.mp3",
        codec_args=["-c:a", "libmp3lame", "-b:a", "128k"],
    )
    _requires_readable(registry, valid)
    source = _truncated(valid)
    with pytest.raises(AudioTruncationError, match="decoded"):
        registry.execute("audio.array.numpy", source_uri=str(source))


def test_truncated_ogg_fails_closed_on_container_eos_probe(tmp_path: Path) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    valid = _encode_with_ffmpeg(
        _tone(tmp_path / "tone.wav"),
        tmp_path / "tone.ogg",
        codec_args=["-c:a", "libvorbis", "-q:a", "4"],
    )
    _requires_readable(registry, valid)
    # A near-end cut is the measured silent case: libsndfile reports 0 frames
    # from the page-less stream without raising. The EOS probe must reject it.
    source = _cut_bytes(valid, 200)
    with pytest.raises(AudioTruncationError, match="truncated"):
        registry.execute("audio.pcm.info", source_uri=str(source))


def test_truncated_aiff_fails_closed_on_container_probe(tmp_path: Path) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    import soundfile as sf

    source = tmp_path / "tone.aiff"
    sf.write(str(source), _zeros(), SAMPLE_RATE, format="AIFF", subtype="PCM_16")
    with pytest.raises(AudioTruncationError, match="truncated"):
        registry.execute("audio.pcm.info", source_uri=str(_truncated(source)))


def _zeros():
    import numpy as np

    t = np.arange(EXPECTED_FRAMES, dtype=np.float64) / SAMPLE_RATE
    return (0.4 * np.sin(2 * math.pi * 440.0 * t)).astype(np.float32)


def test_truncated_flac_fails_closed_never_returns_partial(tmp_path: Path) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    import soundfile as sf

    source = _tone(tmp_path / "tone.flac")
    sf.write(str(source), _zeros(), SAMPLE_RATE, format="FLAC", subtype="PCM_16")
    raw = source.read_bytes()
    truncated = source.with_name("truncated.flac")
    truncated.write_bytes(raw[: len(raw) - 4])
    try:
        sf.info(str(truncated))
    except Exception:  # noqa: BLE001
        pytest.skip("libsndfile does not surface this FLAC truncation")
    with pytest.raises((AudioTruncationError, RuntimeError)):
        registry.execute("audio.array.numpy", source_uri=str(truncated))


def test_streaming_size_sentinels_do_not_false_positive(tmp_path: Path) -> None:
    """Unfinalized (streaming) WAV size sentinels are not reported as truncation.

    libsndfile itself rejects sentinel-sized WAV data chunks; the contract
    here is that the container probe never mislabels them as truncation —
    whichever native outcome follows is fine, a false typed failure is not.
    """
    registry = default_registry()
    _requires_soundfile(registry)
    payload = b"\x00\x00" * 500
    for data_size in (0, 0xFFFFFFFF):
        source = tmp_path / f"streaming-{data_size}.wav"
        source.write_bytes(
            b"RIFF"
            + struct.pack("<I", 4 + 8 + len(payload))
            + b"WAVEdata"
            + struct.pack("<I", data_size)
            + payload
        )
        with pytest.raises(Exception) as excinfo:
            registry.execute("audio.pcm.info", source_uri=str(source))
        assert not isinstance(excinfo.value, AudioTruncationError)


def test_truncated_wav_fails_ffmpeg_transform_before_decode(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")
    registry = default_registry()
    source = _truncated(_tone(tmp_path / "tone.wav"))
    with pytest.raises(AudioTruncationError, match="truncated"):
        registry.execute(
            "audio.effect.gain.ffmpeg",
            source_uri=str(source),
            parameters={"output_uri": str(tmp_path / "gain.wav"), "gain_db": -3.0},
        )


def test_truncated_lossy_input_fails_ffmpeg_transcode_duration_check(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg/ffprobe unavailable")
    registry = default_registry()
    source = _truncated(
        _encode_with_ffmpeg(
            _tone(tmp_path / "tone.wav"),
            tmp_path / "tone.mp3",
            codec_args=["-c:a", "libmp3lame", "-b:a", "128k"],
        )
    )
    output = tmp_path / "transformed.wav"
    with pytest.raises(AudioTruncationError, match="rendered"):
        registry.execute(
            "audio.transform.ffmpeg",
            source_uri=str(source),
            parameters={"output_uri": str(output), "sample_rate": 44100},
        )


def test_require_source_still_raises_file_not_found(tmp_path: Path) -> None:
    registry = default_registry()
    _requires_soundfile(registry)
    with pytest.raises(FileNotFoundError):
        registry.execute("audio.pcm.info", source_uri=str(tmp_path / "missing.wav"))
