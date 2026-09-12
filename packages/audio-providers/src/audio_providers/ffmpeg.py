"""FFmpeg/FFprobe provider.

Uses subprocess boundaries deliberately: FFmpeg remains the codec/canonical
media tool while Python libraries handle scientific array workflows.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path

from audio_kernel.capabilities import (
    AudioCapability,
    AudioTruncationError,
    Availability,
    CapabilityCategory,
    CapabilityResult,
)
from audio_kernel.loudness import LoudnessMeter

from ._util import binary_status, require_source


class FFmpegProvider:
    def __init__(self, *, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> None:
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe

    def capabilities(self) -> tuple[AudioCapability, ...]:
        ffmpeg_ok, _ = binary_status(self.ffmpeg)
        ffprobe_ok, _ = binary_status(self.ffprobe)
        probe_state = Availability.AVAILABLE if ffprobe_ok else Availability.MISSING_BINARY
        ffmpeg_state = Availability.AVAILABLE if ffmpeg_ok else Availability.MISSING_BINARY
        return (
            AudioCapability(
                "media.probe",
                CapabilityCategory.PROBE,
                "ffprobe",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                availability=probe_state,
                detail="ffprobe executable" if ffprobe_ok else "ffprobe not found on PATH",
            ),
            AudioCapability(
                "audio.loudness.ebur128",
                CapabilityCategory.MEASURE,
                "ffmpeg-ebur128",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                availability=ffmpeg_state,
                detail="EBU R128/true-peak measurement via ffmpeg ebur128 filter",
            ),
            AudioCapability(
                "audio.effect.gain.ffmpeg",
                CapabilityCategory.TRANSFORM,
                "ffmpeg-volume",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                output_types=("audio/*",),
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri", "gain_db"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "gain_db": {"type": "number", "minimum": -60, "maximum": 24},
                    },
                },
                availability=ffmpeg_state,
                preview_supported=True,
            ),
            AudioCapability(
                "audio.effect.highpass.ffmpeg",
                CapabilityCategory.TRANSFORM,
                "ffmpeg-highpass",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                output_types=("audio/*",),
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri", "cutoff_hz"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "cutoff_hz": {"type": "number", "exclusiveMinimum": 0},
                    },
                },
                availability=ffmpeg_state,
                preview_supported=True,
            ),
            AudioCapability(
                "audio.effect.lowpass.ffmpeg",
                CapabilityCategory.TRANSFORM,
                "ffmpeg-lowpass",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                output_types=("audio/*",),
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri", "cutoff_hz"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "cutoff_hz": {"type": "number", "exclusiveMinimum": 0},
                    },
                },
                availability=ffmpeg_state,
                preview_supported=True,
            ),
            AudioCapability(
                "audio.effect.compressor.ffmpeg",
                CapabilityCategory.TRANSFORM,
                "ffmpeg-acompressor",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                output_types=("audio/*",),
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "threshold_db": {"type": "number"},
                        "ratio": {"type": "number", "minimum": 1},
                        "attack_ms": {"type": "number", "exclusiveMinimum": 0},
                        "release_ms": {"type": "number", "exclusiveMinimum": 0},
                    },
                },
                availability=ffmpeg_state,
                preview_supported=True,
            ),
            AudioCapability(
                "audio.effect.limiter.ffmpeg",
                CapabilityCategory.TRANSFORM,
                "ffmpeg-alimiter",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                output_types=("audio/*",),
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "limit": {"type": "number", "minimum": 0.0625, "maximum": 1.0},
                    },
                },
                availability=ffmpeg_state,
                preview_supported=True,
            ),
            AudioCapability(
                "audio.transform.ffmpeg",
                CapabilityCategory.TRANSFORM,
                "ffmpeg",
                license_expression="LGPL-2.1-or-later/GPL-2.0-or-later build-dependent",
                output_types=("audio/*",),
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "sample_rate": {"type": "integer", "minimum": 8000},
                        "channels": {"type": "integer", "minimum": 1, "maximum": 8},
                        "codec": {"type": "string"},
                    },
                },
                availability=ffmpeg_state,
                destructive=False,
                preview_supported=True,
            ),
        )

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult:
        params = dict(parameters or {})
        path = require_source(source_uri)
        if capability_id == "media.probe":
            payload = self.probe(path)
            return CapabilityResult(capability_id, payload)
        if capability_id == "audio.loudness.ebur128":
            payload = self.measure_loudness(path)
            return CapabilityResult(capability_id, payload, measurements=payload)
        if capability_id.startswith("audio.effect.") and capability_id.endswith(".ffmpeg"):
            output = params.get("output_uri")
            if not isinstance(output, str) or not output:
                raise ValueError("output_uri is required")
            output_path = Path(output.removeprefix("file://"))
            filter_expr = self._effect_filter(capability_id, params)
            self.filter_audio(path, output_path, filter_expr)
            return CapabilityResult(
                capability_id,
                {"output_uri": str(output_path), "filter": filter_expr},
                artifact_uris=(str(output_path),),
            )
        if capability_id == "audio.transform.ffmpeg":
            output = params.get("output_uri")
            if not isinstance(output, str) or not output:
                raise ValueError("output_uri is required")
            output_path = Path(output.removeprefix("file://"))
            self.transcode(
                path,
                output_path,
                sample_rate=_opt_int(params.get("sample_rate")),
                channels=_opt_int(params.get("channels")),
                codec=str(params["codec"]) if params.get("codec") else None,
            )
            return CapabilityResult(
                capability_id,
                {"output_uri": str(output_path)},
                artifact_uris=(str(output_path),),
            )
        raise KeyError(capability_id)

    def probe(self, path: Path) -> dict[str, object]:
        proc = subprocess.run(
            [
                self.ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration,format_name,bit_rate:stream=index,codec_type,codec_name,sample_rate,channels,channel_layout",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        data = json.loads(proc.stdout)
        return {"format": data.get("format", {}), "streams": data.get("streams", [])}

    def measure_loudness(self, path: Path) -> dict[str, float]:
        proc = subprocess.run(
            [
                self.ffmpeg,
                "-hide_banner",
                "-nostats",
                "-i",
                str(path),
                "-filter_complex",
                "ebur128=peak=true",
                "-f",
                "null",
                "-",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        text = proc.stderr
        summary = text.rsplit("Summary:", 1)[-1]
        integrated = _last_float(r"\bI:\s*(-?\d+(?:\.\d+)?)\s+LUFS", summary)
        lra = _last_float(r"\bLRA:\s*(-?\d+(?:\.\d+)?)\s+LU", summary)
        true_peak = _last_float(r"\bPeak:\s*(-?\d+(?:\.\d+)?)\s+dBFS", summary)
        return {
            "integrated_lufs": integrated,
            "loudness_range_lu": lra,
            "true_peak_dbtp": true_peak,
        }

    def transcode(
        self,
        source: Path,
        output: Path,
        *,
        sample_rate: int | None = None,
        channels: int | None = None,
        codec: str | None = None,
    ) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        cmd = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(source)]
        if sample_rate:
            cmd += ["-ar", str(sample_rate)]
        if channels:
            cmd += ["-ac", str(channels)]
        if codec:
            cmd += ["-c:a", codec]
        cmd.append(str(output))
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        self._verify_rendered_duration(source, output)

    def filter_audio(self, source: Path, output: Path, filter_expr: str) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                self.ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source),
                "-af",
                filter_expr,
                str(output),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        self._verify_rendered_duration(source, output)

    def _probe_duration(self, path: Path) -> float | None:
        proc = subprocess.run(
            [
                self.ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        try:
            value = json.loads(proc.stdout).get("format", {}).get("duration")
        except json.JSONDecodeError:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _verify_rendered_duration(self, source: Path, output: Path) -> None:
        """Fail closed when ffmpeg rendered less programme than declared.

        Measured fail-open: ffmpeg exits 0 with empty stderr at -loglevel error
        on a truncated WAV/MP3 and writes only the decodable prefix. RIFF,
        AIFF and Ogg inputs are already rejected by the container probe in
        require_source(); estimate-based containers (MP3) are caught here by
        comparing the rendered extent against the declared source duration.
        All transforms in this provider preserve programme duration, and valid
        lossy encodes render slightly LONGER (encoder delay), so the check is
        one-sided with a small tolerance.
        """
        declared = self._probe_duration(source)
        rendered = self._probe_duration(output)
        if declared is None or rendered is None:
            return
        tolerance = max(declared * 0.02, 0.25)
        if rendered < declared - tolerance:
            raise AudioTruncationError(
                f"truncated audio rejected: ffmpeg rendered {rendered:.3f}s from a "
                f"source declaring {declared:.3f}s ({output})"
            )

    @staticmethod
    def _effect_filter(capability_id: str, params: Mapping[str, object]) -> str:
        if capability_id == "audio.effect.gain.ffmpeg":
            gain = _bounded_float(params.get("gain_db"), "gain_db", -60.0, 24.0)
            return f"volume={gain:.6f}dB"
        if capability_id == "audio.effect.highpass.ffmpeg":
            cutoff = _bounded_float(params.get("cutoff_hz"), "cutoff_hz", 1.0, 20000.0)
            return f"highpass=f={cutoff:.6f}"
        if capability_id == "audio.effect.lowpass.ffmpeg":
            cutoff = _bounded_float(params.get("cutoff_hz"), "cutoff_hz", 20.0, 48000.0)
            return f"lowpass=f={cutoff:.6f}"
        if capability_id == "audio.effect.compressor.ffmpeg":
            threshold_db = _bounded_float(
                params.get("threshold_db", -18.0), "threshold_db", -80.0, 0.0
            )
            ratio = _bounded_float(params.get("ratio", 4.0), "ratio", 1.0, 20.0)
            attack = _bounded_float(params.get("attack_ms", 20.0), "attack_ms", 0.01, 2000.0)
            release = _bounded_float(params.get("release_ms", 250.0), "release_ms", 0.01, 9000.0)
            # FFmpeg acompressor uses a linear amplitude threshold, not dB.
            threshold = 10 ** (threshold_db / 20.0)
            return (
                f"acompressor=threshold={threshold:.8f}:ratio={ratio:.6f}:"
                f"attack={attack:.6f}:release={release:.6f}"
            )
        if capability_id == "audio.effect.limiter.ffmpeg":
            limit = _bounded_float(params.get("limit", 0.89125094), "limit", 0.0625, 1.0)
            return f"alimiter=limit={limit:.8f}:level=false"
        raise KeyError(capability_id)


class FFmpegLoudnessMeter(LoudnessMeter):
    def __init__(self, provider: FFmpegProvider | None = None) -> None:
        self.provider = provider or FFmpegProvider()

    def _measure(self, uri: str) -> dict[str, float]:
        return self.provider.measure_loudness(require_source(uri))

    def integrated_lufs(self, canonical_uri: str) -> float:
        return self._measure(canonical_uri)["integrated_lufs"]

    def true_peak_dbtp(self, canonical_uri: str) -> float:
        return self._measure(canonical_uri)["true_peak_dbtp"]

    def loudness_range_lu(self, canonical_uri: str) -> float:
        return self._measure(canonical_uri)["loudness_range_lu"]


def _last_float(pattern: str, text: str) -> float:
    values = re.findall(pattern, text)
    if not values:
        raise RuntimeError(f"ffmpeg ebur128 summary did not contain {pattern}")
    value = float(values[-1])
    if not math.isfinite(value):
        raise RuntimeError("ffmpeg returned a non-finite loudness value")
    return value


def _bounded_float(value: object, name: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    number = float(value)
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return number


def _opt_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("integer parameter expected")
    return value


__all__ = ["FFmpegLoudnessMeter", "FFmpegProvider"]
