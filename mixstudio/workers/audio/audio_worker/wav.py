"""Strict RIFF/WAVE container parsing plus waveform encoding and decoding (stdlib only)."""

from __future__ import annotations

import hashlib
import math
import os
import struct
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from audio_kernel.capabilities import AudioNonFiniteError, AudioTruncationError

from .errors import WorkerError

MAX_SAMPLES = 480_000
MAX_POINTS = 2048
_PCM_BITS = frozenset({16, 24, 32})
_FLOAT_BITS = frozenset({32})


@dataclass(frozen=True, slots=True)
class WavContainer:
    sample_rate: int
    channels: int
    bits_per_sample: int
    audio_format: int
    block_align: int
    data_offset: int
    data_size: int
    frame_count: int
    file_size: int


def validate_points(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_POINTS:
        raise WorkerError(
            "INVALID_REQUEST", f"points must be an integer between 1 and {MAX_POINTS}"
        )
    return value


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def publish_create_only(temp: Path, target: Path) -> None:
    try:
        os.link(temp, target)
    except FileExistsError as exc:
        raise WorkerError("CONFLICT", f"output already exists: {target.name}") from exc
    except OSError as exc:
        raise WorkerError(
            "IO_FAILED", f"cannot publish output: {exc}", exit_code=3
        ) from exc


def parse_container(path: Path) -> WavContainer:
    """Validate RIFF/WAVE structure, rejecting truncation and unsupported layouts."""
    try:
        size = path.stat().st_size
        handle = path.open("rb")
    except OSError as exc:
        raise WorkerError("NOT_FOUND", f"wav file unavailable: {path.name}") from exc
    with handle:
        header = handle.read(12)
        if len(header) < 12:
            if header.startswith(b"RIFF"):
                raise AudioTruncationError(f"truncated wav: header has {len(header)} bytes")
            raise WorkerError("INVALID_MEDIA", "wav header is incomplete")
        riff = header[:4]
        riff_size = struct.unpack("<I", header[4:8])[0]
        wave = header[8:12]
        if riff != b"RIFF" or wave != b"WAVE":
            raise WorkerError("INVALID_MEDIA", "not a RIFF/WAVE file")
        if riff_size == 0xFFFFFFFF:
            raise WorkerError("INVALID_MEDIA", "wav streaming size sentinel is unsupported")
        if riff_size < 4:
            raise WorkerError("INVALID_MEDIA", "wav RIFF size is invalid")
        declared_end = 8 + riff_size
        if declared_end > size:
            raise AudioTruncationError(
                f"truncated wav: RIFF declares {declared_end} bytes, file has {size}"
            )
        fmt_info: tuple[int, int, int, int, int, int] | None = None
        data_info: tuple[int, int] | None = None
        offset = 12
        while offset + 8 <= declared_end:
            handle.seek(offset)
            chunk_header = handle.read(8)
            if len(chunk_header) < 8:
                break
            chunk_id = chunk_header[:4]
            chunk_size = struct.unpack("<I", chunk_header[4:8])[0]
            data_start = offset + 8
            if chunk_size == 0xFFFFFFFF:
                raise WorkerError(
                    "INVALID_MEDIA", f"streaming size sentinel on chunk {chunk_id!r}"
                )
            chunk_end = data_start + chunk_size
            if chunk_end > size:
                raise AudioTruncationError(
                    f"truncated wav: chunk {chunk_id!r} declares {chunk_size} bytes, "
                    f"only {max(0, size - data_start)} available"
                )
            if chunk_end > declared_end:
                raise WorkerError("INVALID_MEDIA", "wav chunk exceeds declared RIFF size")
            if chunk_id == b"fmt ":
                if fmt_info is not None:
                    raise WorkerError("INVALID_MEDIA", "duplicate fmt chunk")
                if chunk_size < 16:
                    raise WorkerError("INVALID_MEDIA", "fmt chunk is too short")
                handle.seek(data_start)
                fmt_bytes = handle.read(16)
                (
                    audio_format,
                    channels,
                    sample_rate,
                    byte_rate,
                    block_align,
                    bits,
                ) = struct.unpack("<HHIIHH", fmt_bytes)
                if audio_format == 1:
                    if bits not in _PCM_BITS:
                        raise WorkerError("INVALID_MEDIA", f"unsupported PCM bit depth {bits}")
                elif audio_format == 3:
                    if bits not in _FLOAT_BITS:
                        raise WorkerError("INVALID_MEDIA", f"unsupported float bit depth {bits}")
                else:
                    raise WorkerError(
                        "INVALID_MEDIA", f"unsupported wav format tag {audio_format}"
                    )
                if not 1 <= channels <= 8:
                    raise WorkerError("INVALID_MEDIA", f"unsupported channel count {channels}")
                if not 8000 <= sample_rate <= 192000:
                    raise WorkerError("INVALID_MEDIA", f"unsupported sample rate {sample_rate}")
                expected_align = channels * (bits // 8)
                if block_align != expected_align:
                    raise WorkerError("INVALID_MEDIA", "wav block alignment is inconsistent")
                if byte_rate != sample_rate * block_align:
                    raise WorkerError("INVALID_MEDIA", "wav byte rate is inconsistent")
                fmt_info = (audio_format, channels, sample_rate, byte_rate, block_align, bits)
            elif chunk_id == b"data":
                if data_info is not None:
                    raise WorkerError("INVALID_MEDIA", "duplicate data chunk")
                data_info = (data_start, chunk_size)
            offset = chunk_end + (chunk_size % 2)
        if fmt_info is None or data_info is None:
            raise WorkerError("INVALID_MEDIA", "wav is missing fmt or data chunk")
        audio_format, channels, sample_rate, _byte_rate, block_align, bits = fmt_info
        data_offset, data_size = data_info
        if data_size == 0:
            raise WorkerError("INVALID_MEDIA", "wav data chunk is empty")
        if data_size % block_align != 0:
            raise WorkerError("INVALID_MEDIA", "wav data size is not frame aligned")
        return WavContainer(
            sample_rate=sample_rate,
            channels=channels,
            bits_per_sample=bits,
            audio_format=audio_format,
            block_align=block_align,
            data_offset=data_offset,
            data_size=data_size,
            frame_count=data_size // block_align,
            file_size=size,
        )


def _iter_samples(chunk: bytes, audio_format: int, bits: int) -> Iterator[float]:
    if audio_format == 1 and bits == 16:
        for (raw,) in struct.iter_unpack("<h", chunk):
            yield raw / 32768.0
    elif audio_format == 1 and bits == 24:
        for offset in range(0, len(chunk), 3):
            raw = int.from_bytes(chunk[offset : offset + 3], "little", signed=True)
            yield raw / 8388608.0
    elif audio_format == 1 and bits == 32:
        for (raw,) in struct.iter_unpack("<i", chunk):
            yield raw / 2147483648.0
    elif audio_format == 3 and bits == 32:
        for (raw,) in struct.iter_unpack("<f", chunk):
            yield raw
    else:
        raise WorkerError("INVALID_MEDIA", "unsupported wav sample format")


def decode_waveform(path: Path, container: WavContainer, points: int = 64) -> dict[str, object]:
    """Decode every sample, computing peak/RMS and bucketed waveform peaks."""
    point_count = validate_points(points)
    frame_count = container.frame_count
    if frame_count <= 0:
        raise WorkerError("INVALID_MEDIA", "wav has no frames")
    bucket_count = min(point_count, frame_count)
    buckets = [0.0] * bucket_count
    channels = container.channels
    frame_bytes = container.block_align
    peak = 0.0
    sum_sq = 0.0
    frame_index = 0
    channel_index = 0
    frame_peak = 0.0
    try:
        handle = path.open("rb")
    except OSError as exc:
        raise WorkerError("NOT_FOUND", f"wav file unavailable: {path.name}") from exc
    with handle:
        handle.seek(container.data_offset)
        remaining = container.data_size
        chunk_frames = max(1, 65_536 // frame_bytes)
        while remaining > 0:
            chunk = handle.read(min(remaining, chunk_frames * frame_bytes))
            if not chunk or len(chunk) % frame_bytes != 0:
                raise AudioTruncationError("truncated wav: data ended before declared size")
            remaining -= len(chunk)
            for value in _iter_samples(chunk, container.audio_format, container.bits_per_sample):
                if not math.isfinite(value):
                    raise AudioNonFiniteError(f"non-finite sample at frame {frame_index}")
                magnitude = abs(value)
                if magnitude > peak:
                    peak = magnitude
                if magnitude > frame_peak:
                    frame_peak = magnitude
                sum_sq += value * value
                channel_index += 1
                if channel_index == channels:
                    bucket = min(bucket_count - 1, frame_index * bucket_count // frame_count)
                    if frame_peak > buckets[bucket]:
                        buckets[bucket] = frame_peak
                    frame_peak = 0.0
                    channel_index = 0
                    frame_index += 1
    if remaining != 0 or frame_index != frame_count:
        raise AudioTruncationError(
            f"truncated wav: decoded {frame_index} of {frame_count} frames"
        )
    sample_count = frame_count * channels
    return {
        "audioFormat": "pcm" if container.audio_format == 1 else "float",
        "bitsPerSample": container.bits_per_sample,
        "sampleRate": container.sample_rate,
        "channels": channels,
        "frameCount": frame_count,
        "sampleCount": sample_count,
        "durationSeconds": frame_count / container.sample_rate,
        "peak": peak,
        "rms": math.sqrt(sum_sq / sample_count),
        "peaks": [round(value, 9) for value in buckets],
        "sha256": sha256_file(path),
    }


def read_waveform(path: Path, points: int = 64) -> dict[str, object]:
    container = parse_container(path)
    return decode_waveform(path, container, points)


def write_wavefile(
    target: Path,
    *,
    sample_rate: int,
    channels: int,
    samples: Sequence[object],
) -> dict[str, object]:
    """Encode normalized samples to PCM16 WAV, read it back, then publish create-only."""
    if (
        isinstance(sample_rate, bool)
        or not isinstance(sample_rate, int)
        or not 8000 <= sample_rate <= 192000
    ):
        raise WorkerError("INVALID_REQUEST", "sample_rate must be an integer from 8000 to 192000")
    if isinstance(channels, bool) or not isinstance(channels, int) or not 1 <= channels <= 8:
        raise WorkerError("INVALID_REQUEST", "channels must be an integer from 1 to 8")
    if not isinstance(samples, Sequence) or isinstance(samples, (str, bytes)):
        raise WorkerError("INVALID_REQUEST", "samples must be an array of numbers")
    if not samples or len(samples) > MAX_SAMPLES:
        raise WorkerError(
            "INVALID_REQUEST", f"samples must contain between 1 and {MAX_SAMPLES} values"
        )
    if len(samples) % channels != 0:
        raise WorkerError("INVALID_REQUEST", "samples length must be a multiple of channels")
    pcm = bytearray()
    for index, sample in enumerate(samples):
        if isinstance(sample, bool) or not isinstance(sample, (int, float)):
            raise WorkerError("INVALID_REQUEST", f"samples[{index}] must be numeric")
        value = float(sample)
        if not math.isfinite(value) or value < -1.0 or value > 1.0:
            raise WorkerError(
                "INVALID_REQUEST", f"samples[{index}] must be finite and within [-1, 1]"
            )
        quantized = max(-32768, min(32767, round(value * 32767.0)))
        pcm.extend(struct.pack("<h", quantized))
    data_size = len(pcm)
    block_align = channels * 2
    byte_rate = sample_rate * block_align
    header = (
        b"RIFF"
        + struct.pack("<I", 36 + data_size)
        + b"WAVE"
        + b"fmt "
        + struct.pack("<IHHIIHH", 16, 1, channels, sample_rate, byte_rate, block_align, 16)
        + b"data"
        + struct.pack("<I", data_size)
    )
    temp = target.parent / f".mixstudio-tmp-{uuid.uuid4().hex}.wav"
    try:
        try:
            with temp.open("xb") as handle:
                handle.write(header)
                handle.write(pcm)
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise WorkerError(
                "IO_FAILED", f"cannot write output wav: {exc}", exit_code=3
            ) from exc
        container = parse_container(temp)
        decoded = decode_waveform(temp, container, 64)
        publish_create_only(temp, target)
        return {
            "sampleRate": container.sample_rate,
            "channels": container.channels,
            "bitsPerSample": container.bits_per_sample,
            "audioFormat": "pcm",
            "frameCount": container.frame_count,
            "sampleCount": container.frame_count * container.channels,
            "durationSeconds": container.frame_count / container.sample_rate,
            "peak": decoded["peak"],
            "rms": decoded["rms"],
            "bytes": target.stat().st_size,
            "sha256": sha256_file(target),
        }
    finally:
        temp.unlink(missing_ok=True)
