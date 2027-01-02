"""Controlled local FFmpeg/FFprobe adapter with fixed argv and explicit protocols."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from audio_kernel.capabilities import AudioTruncationError

from .errors import WorkerError
from .protocol import ToolConfig
from .wav import (
    WavContainer,
    decode_waveform,
    parse_container,
    publish_create_only,
    sha256_file,
)

FORMAT_WHITELIST = (
    "wav,flac,mp3,aac,ogg,opus,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts"
)
_NUMERIC = re.compile(r"^\d+(?:\.\d+)?$")
_PROBE_ENTRIES = (
    "format=format_name,duration:"
    "stream=index,codec_type,codec_name,sample_rate,channels,width,height"
)


def tool_available(command: str) -> bool:
    if any(separator in command for separator in ("/", "\\")) or ":" in command:
        return Path(command).is_file()
    return shutil.which(command) is not None


def _run_tool(
    argv: list[str], timeout_seconds: float, failure_code: str
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment.pop("FFREPORT", None)
    try:
        return subprocess.run(
            argv,
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
            env=environment,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkerError(
            "TIMEOUT", f"{Path(argv[0]).name} timed out", exit_code=3
        ) from exc
    except FileNotFoundError as exc:
        raise WorkerError("TOOL_MISSING", f"tool not found: {argv[0]}", exit_code=3) from exc
    except OSError as exc:
        raise WorkerError(
            failure_code, f"tool failed to start: {exc}", exit_code=3
        ) from exc


def _failure_message(result: subprocess.CompletedProcess[str]) -> str:
    message = (result.stderr or result.stdout or "").strip()
    if not message:
        return f"exit {result.returncode}"
    return message[:500]


def _numeric_probe(value: object) -> int | float:
    if isinstance(value, bool):
        raise WorkerError("INVALID_MEDIA", "probe numeric value is invalid", exit_code=3)
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str) and _NUMERIC.match(value):
        number = float(value)
    else:
        raise WorkerError("INVALID_MEDIA", "probe numeric value is invalid", exit_code=3)
    if not math.isfinite(number) or number < 0:
        raise WorkerError("INVALID_MEDIA", "probe numeric value is invalid", exit_code=3)
    return int(number) if number.is_integer() else number


def probe_file(path: Path, tools: ToolConfig, timeout_seconds: float) -> dict[str, object]:
    argv = [
        tools.ffprobe,
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        FORMAT_WHITELIST,
        "-show_entries",
        _PROBE_ENTRIES,
        "-of",
        "json",
        "-i",
        str(path),
    ]
    result = _run_tool(argv, timeout_seconds, "PROBE_FAILED")
    if result.returncode != 0:
        raise WorkerError("PROBE_FAILED", _failure_message(result), exit_code=3)
    try:
        data = json.loads(result.stdout)
    except ValueError as exc:
        raise WorkerError("INVALID_MEDIA", "probe output is not JSON", exit_code=3) from exc
    if not isinstance(data, dict):
        raise WorkerError("INVALID_MEDIA", "probe output is not an object", exit_code=3)
    format_value = data.get("format")
    streams_value = data.get("streams")
    if not isinstance(format_value, dict) or not isinstance(streams_value, list):
        raise WorkerError("INVALID_MEDIA", "probe output lacks format or streams", exit_code=3)
    format_name = format_value.get("format_name")
    if not isinstance(format_name, str) or not format_name:
        raise WorkerError("INVALID_MEDIA", "probe format_name is invalid", exit_code=3)
    tracks: list[dict[str, object]] = []
    seen: set[int] = set()
    for raw_stream in streams_value:
        if not isinstance(raw_stream, dict):
            raise WorkerError("INVALID_MEDIA", "probe stream is not an object", exit_code=3)
        codec_type = raw_stream.get("codec_type")
        if codec_type not in ("audio", "video"):
            continue
        index = raw_stream.get("index")
        codec = raw_stream.get("codec_name")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0 or index in seen:
            raise WorkerError("INVALID_MEDIA", "probe stream index is invalid", exit_code=3)
        if not isinstance(codec, str) or not codec:
            raise WorkerError("INVALID_MEDIA", "probe stream codec is invalid", exit_code=3)
        seen.add(index)
        item: dict[str, object] = {"index": index, "type": codec_type, "codec": codec}
        if codec_type == "audio":
            sample_rate = raw_stream.get("sample_rate")
            if sample_rate is not None:
                parsed_rate = _numeric_probe(sample_rate)
                if not isinstance(parsed_rate, int) or parsed_rate < 1:
                    raise WorkerError(
                        "INVALID_MEDIA", "probe sample rate is invalid", exit_code=3
                    )
                item["sampleRate"] = parsed_rate
            channels = raw_stream.get("channels")
            if channels is not None:
                if isinstance(channels, bool) or not isinstance(channels, int) or channels < 1:
                    raise WorkerError("INVALID_MEDIA", "probe channels is invalid", exit_code=3)
                item["channels"] = channels
        else:
            for key in ("width", "height"):
                value = raw_stream.get(key)
                if value is not None:
                    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                        raise WorkerError(
                            "INVALID_MEDIA", f"probe {key} is invalid", exit_code=3
                        )
                    item[key] = value
        tracks.append(item)
    if not tracks:
        raise WorkerError("INVALID_MEDIA", "probe found no audio or video stream", exit_code=3)
    duration_raw = format_value.get("duration")
    duration: float | None
    if duration_raw is None or duration_raw == "N/A":
        duration = None
    else:
        duration = float(_numeric_probe(duration_raw))
    return {"format": format_name, "durationSeconds": duration, "streams": tracks}


def _verify_rendered(
    source_probe: dict[str, object],
    source_container: WavContainer | None,
    output_probe: dict[str, object],
    output_container: WavContainer,
) -> None:
    if source_container is not None:
        if (
            output_container.sample_rate != source_container.sample_rate
            or output_container.channels != source_container.channels
        ):
            raise WorkerError(
                "FORMAT_MISMATCH",
                "gain transform changed sample rate or channel count",
                exit_code=3,
            )
        if output_container.frame_count < source_container.frame_count:
            raise AudioTruncationError(
                "truncated audio rejected: ffmpeg rendered "
                f"{output_container.frame_count} frames from source with "
                f"{source_container.frame_count}"
            )
        if output_container.frame_count != source_container.frame_count:
            raise WorkerError(
                "DURATION_MISMATCH",
                "rendered frame count "
                f"{output_container.frame_count} != {source_container.frame_count}",
                exit_code=3,
            )
        return
    declared = source_probe.get("durationSeconds")
    rendered = output_probe.get("durationSeconds")
    if isinstance(declared, (int, float)) and isinstance(rendered, (int, float)):
        tolerance = max(float(declared) * 0.02, 0.25)
        if float(rendered) < float(declared) - tolerance:
            raise AudioTruncationError(
                f"truncated audio rejected: ffmpeg rendered {float(rendered):.3f}s from a "
                f"source declaring {float(declared):.3f}s"
            )


def apply_gain(
    source: Path,
    output: Path,
    *,
    gain_db: float,
    tools: ToolConfig,
    timeout_seconds: float,
) -> dict[str, object]:
    if isinstance(gain_db, bool) or not isinstance(gain_db, (int, float)):
        raise ValueError("gain_db must be numeric")
    gain = float(gain_db)
    if not math.isfinite(gain) or not -60.0 <= gain <= 24.0:
        raise ValueError("gain_db must be between -60 and 24")
    source_probe = probe_file(source, tools, timeout_seconds)
    source_streams = source_probe.get("streams")
    if not isinstance(source_streams, list) or not any(
        isinstance(stream, dict) and stream.get("type") == "audio"
        for stream in source_streams
    ):
        raise WorkerError("INVALID_MEDIA", "source has no audio stream", exit_code=3)
    source_format = str(source_probe.get("format", ""))
    source_container: WavContainer | None = None
    if "wav" in source_format.split(","):
        source_container = parse_container(source)
    temp = output.parent / f".mixstudio-tmp-{uuid.uuid4().hex}.wav"
    filter_expression = f"volume={gain:.6f}dB"
    argv = [
        tools.ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        FORMAT_WHITELIST,
        "-i",
        str(source),
        "-map",
        "0:a:0",
        "-vn",
        "-sn",
        "-dn",
        "-af",
        filter_expression,
        "-map_metadata",
        "-1",
        "-fflags",
        "+bitexact",
        "-c:a",
        "pcm_s16le",
        "-f",
        "wav",
        "-n",
        str(temp),
    ]
    try:
        result = _run_tool(argv, timeout_seconds, "FFMPEG_FAILED")
        if result.returncode != 0:
            raise WorkerError("FFMPEG_FAILED", _failure_message(result), exit_code=3)
        output_container = parse_container(temp)
        output_decoded = decode_waveform(temp, output_container, 64)
        output_probe = probe_file(temp, tools, timeout_seconds)
        _verify_rendered(source_probe, source_container, output_probe, output_container)
        output_bytes = temp.stat().st_size
        digest = sha256_file(temp)
        publish_create_only(temp, output)
    finally:
        temp.unlink(missing_ok=True)
    return {
        "filter": filter_expression,
        "gainDb": gain,
        "sampleRate": output_container.sample_rate,
        "channels": output_container.channels,
        "frameCount": output_container.frame_count,
        "durationSeconds": output_container.frame_count / output_container.sample_rate,
        "peak": output_decoded["peak"],
        "rms": output_decoded["rms"],
        "bytes": output_bytes,
        "sha256": digest,
    }
