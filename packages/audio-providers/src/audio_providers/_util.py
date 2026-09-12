from __future__ import annotations

import importlib
import importlib.metadata
import shutil
import struct
from pathlib import Path
from typing import Any

from audio_kernel.capabilities import AudioTruncationError

# RIFF chunk sizes meaning "not finalized / declared elsewhere".
_UNKNOWN_SIZE = (0, 0xFFFFFFFF)

# libsndfile has no authoritative MP3 frame count (Xing/Info tag or bitrate
# estimate). Measured estimate slack on valid Xing-less files is ~0.5%, while
# truncations decode far below the declaration, so a small one-sided tolerance
# separates the two without rejecting valid lossy input (LOCAL-07).
_MP3_TOLERANCE_RATIO = 0.02
_MP3_TOLERANCE_MIN_SECONDS = 0.25


def module_status(module: str) -> tuple[bool, str | None]:
    try:
        importlib.import_module(module)
    except Exception:
        return False, None
    try:
        return True, importlib.metadata.version(module.replace("_", "-"))
    except importlib.metadata.PackageNotFoundError:
        return True, None


def binary_status(name: str) -> tuple[bool, str | None]:
    path = shutil.which(name)
    return bool(path), path


def require_source(source_uri: str | None) -> Path:
    if not source_uri:
        raise ValueError("source_uri is required")
    if source_uri.startswith("file://"):
        source_uri = source_uri[7:]
    path = Path(source_uri)
    if not path.is_file():
        raise FileNotFoundError(path)
    verify_container_integrity(path)
    return path


def verify_container_integrity(path: Path) -> None:
    """Fail closed on files whose container declares more audio than exists.

    libsndfile clamps WAV/AIFF frame counts to whatever is physically present
    (measured: a half-truncated PCM WAV reports the truncated count from both
    ``sf.info()`` and ``sf.read()``), so header-vs-decode comparisons cannot
    see WAV/AIFF truncation; the chunk declarations stay authoritative and are
    checked here at byte level. A truncated Ogg stream is detected via the
    end-of-stream flag on its pages (libsndfile silently returns whatever
    decoded). Formats without a checkable declaration (FLAC, MP3, ...) pass
    through: FLAC raises natively on short decodes, MP3 is checked after
    decode in :func:`read_audio`.
    """
    with path.open("rb") as handle:
        magic = handle.read(4)
    if magic == b"RIFF":
        _verify_riff(path, is_rf64=False)
    elif magic == b"RF64":
        _verify_riff(path, is_rf64=True)
    elif magic == b"FORM":
        _verify_aiff(path)
    elif magic == b"OggS":
        _verify_ogg_final_page(path)


def read_audio(path: Path, *, dtype: str, always_2d: bool) -> tuple[Any, int]:
    """Validated :func:`soundfile.read` for every provider decode site.

    Raises :class:`AudioTruncationError` when the decoded frame count falls
    short of the container's declared frame count, so a truncated file can
    never surface as a silently partial result.
    """
    import soundfile as sf

    audio, sample_rate = sf.read(str(path), dtype=dtype, always_2d=always_2d)
    info = sf.info(str(path))
    declared_frames = int(info.frames)
    decoded_frames = int(audio.shape[0])
    if decoded_frames < declared_frames:
        container_format = str(info.format).upper()
        if container_format == "MP3":
            # Estimate-based count: tolerate small estimate error, never a
            # large shortfall. Decoding MORE than declared is not truncation.
            tolerance = max(
                declared_frames * _MP3_TOLERANCE_RATIO,
                _MP3_TOLERANCE_MIN_SECONDS * int(info.samplerate),
            )
            if declared_frames - decoded_frames <= tolerance:
                return audio, int(sample_rate)
        raise AudioTruncationError(
            f"truncated audio rejected: {path} decoded {decoded_frames} frames "
            f"but the container declares {declared_frames} ({container_format})"
        )
    return audio, int(sample_rate)


def _reject_short_extent(
    path: Path, *, kind: str, declared: int, available: int, unit: str
) -> None:
    if declared > available:
        raise AudioTruncationError(
            f"truncated audio rejected: {kind} in {path} declares {declared} {unit} "
            f"but only {available} {unit} are present"
        )


def _riff_chunk(handle: Any, offset: int) -> tuple[bytes, int]:
    handle.seek(offset)
    header = handle.read(8)
    return header[:4], struct.unpack("<I", header[4:8])[0]


def _verify_riff(path: Path, *, is_rf64: bool) -> None:
    file_size = path.stat().st_size
    if file_size < 12:
        return
    with path.open("rb") as handle:
        handle.seek(4)
        riff_size = struct.unpack("<I", handle.read(4))[0]
        rf64_data_size: int | None = None
        offset = 12
        if is_rf64:
            chunk_id, chunk_size = _riff_chunk(handle, offset)
            if chunk_id == b"ds64" and chunk_size >= 16:
                handle.seek(offset + 8)
                riff_size = struct.unpack("<Q", handle.read(8))[0]
                rf64_data_size = struct.unpack("<Q", handle.read(8))[0]
                offset += 8 + chunk_size + (chunk_size & 1)
        data_offset: int | None = None
        data_size: int | None = None
        while offset + 8 <= file_size:
            chunk_id, chunk_size = _riff_chunk(handle, offset)
            if chunk_id == b"data":
                data_offset = offset + 8
                data_size = chunk_size
                break
            if chunk_id == b"ds64" and chunk_size >= 16:
                handle.seek(offset + 16)
                rf64_data_size = struct.unpack("<Q", handle.read(8))[0]
            offset += 8 + chunk_size + (chunk_size & 1)
        if data_size is not None and data_size not in _UNKNOWN_SIZE:
            _reject_short_extent(
                path,
                kind="RIFF data chunk",
                declared=data_size,
                available=file_size - (data_offset or 0),
                unit="data bytes",
            )
            return
        if rf64_data_size is not None:
            _reject_short_extent(
                path,
                kind="RF64 ds64 chunk",
                declared=rf64_data_size,
                available=file_size - (data_offset or 0),
                unit="data bytes",
            )
            return
        if riff_size in _UNKNOWN_SIZE:
            # Unfinalized stream without any concrete declaration: nothing
            # checkable at byte level, and decoding more would guess.
            return
        declared_file = riff_size + 8
        if declared_file > file_size:
            raise AudioTruncationError(
                f"truncated audio rejected: RIFF container in {path} declares "
                f"{declared_file} total bytes but only {file_size} bytes are present"
            )


def _verify_aiff(path: Path) -> None:
    file_size = path.stat().st_size
    if file_size < 12:
        return
    with path.open("rb") as handle:
        offset = 12
        while offset + 8 <= file_size:
            handle.seek(offset)
            header = handle.read(8)
            chunk_id = header[:4]
            (chunk_size,) = struct.unpack(">I", header[4:8])
            if chunk_id == b"SSND":
                # SSND payload starts with an 8-byte offset/blockSize pair.
                _reject_short_extent(
                    path,
                    kind="AIFF SSND chunk",
                    declared=chunk_size - 8,
                    available=file_size - (offset + 16),
                    unit="data bytes",
                )
                return
            offset += 8 + chunk_size + (chunk_size & 1)


def _verify_ogg_final_page(path: Path) -> None:
    """Structural Ogg page walk: a finalized stream ends on a complete page
    carrying the EOS header flag (0x04).

    Measured failure mode this closes: cutting bytes inside the final page
    leaves the EOS flag readable, and libsndfile silently returns only the
    pages that survive (a near-end truncation reports 0 frames without
    error). The walk therefore requires the last parseable page to be both
    complete (declared extent within the file) and EOS-flagged. Trailing
    non-page bytes after a complete EOS page are tolerated.
    """
    file_size = path.stat().st_size
    saw_page = False
    last_page_eos = False
    with path.open("rb") as handle:
        offset = 0
        while offset + 27 <= file_size:
            handle.seek(offset)
            header = handle.read(27)
            if header[:4] != b"OggS" or header[4] != 0:
                break  # structure ended (trailing non-page bytes)
            segments = header[26]
            seg_table = handle.read(segments)
            if len(seg_table) < segments:
                break  # cut inside the page header itself
            saw_page = True
            last_page_eos = bool(header[5] & 0x04)
            page_end = offset + 27 + segments + sum(seg_table)
            if page_end > file_size:
                raise AudioTruncationError(
                    f"truncated audio rejected: final Ogg page in {path} declares "
                    f"{page_end} bytes but the file has {file_size} bytes"
                )
            offset = page_end
    if saw_page and not last_page_eos:
        raise AudioTruncationError(
            f"truncated audio rejected: Ogg stream in {path} ends without a "
            f"complete end-of-stream page"
        )


def json_scalar(value: Any) -> Any:
    item = getattr(value, "item", None)
    if callable(item):
        return item()
    return value
