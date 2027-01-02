"""audio-kernel capability contract adapter for the controlled MixStudio audio worker."""

from __future__ import annotations

import math
from collections.abc import Mapping

from audio_kernel.capabilities import (
    AudioCapability,
    Availability,
    CapabilityCategory,
    CapabilityNotRegistered,
    CapabilityRegistry,
    CapabilityResult,
)

from .errors import WorkerError
from .ffmpeg import apply_gain, probe_file, tool_available
from .protocol import PathGuard, ToolConfig
from .wav import read_waveform, validate_points, write_wavefile

KNOWN_CAPABILITIES = (
    "media.probe",
    "audio.effect.gain.ffmpeg",
    "audio.waveform.read",
    "audio.waveform.write",
)
_FFMPEG_LICENSE = "LGPL-2.1-or-later/GPL-2.0-or-later build-dependent"
_GAIN_SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["output_uri", "gain_db"],
    "properties": {
        "output_uri": {"type": "string"},
        "gain_db": {"type": "number", "minimum": -60, "maximum": 24},
    },
}
_READ_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"points": {"type": "integer", "minimum": 1, "maximum": 2048}},
}
_WRITE_SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["output_uri", "sample_rate", "channels", "samples"],
    "properties": {
        "output_uri": {"type": "string"},
        "sample_rate": {"type": "integer", "minimum": 8000, "maximum": 192000},
        "channels": {"type": "integer", "minimum": 1, "maximum": 8},
    },
}


def _require_source(source_uri: str | None, capability_id: str) -> str:
    if not isinstance(source_uri, str) or not source_uri:
        raise WorkerError("INVALID_REQUEST", f"{capability_id} requires a source path")
    return source_uri


def _require_string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise WorkerError("INVALID_REQUEST", f"{label} must be a non-empty string")
    return value


def _require_int(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise WorkerError("INVALID_REQUEST", f"{label} must be an integer")
    return value


class ControlledAudioProvider:
    """Adapt local FFmpeg/FFprobe and strict WAV I/O onto AudioCapabilityProvider."""

    def __init__(self, guard: PathGuard, tools: ToolConfig, timeout_seconds: float) -> None:
        self.guard = guard
        self.tools = tools
        self.timeout_seconds = timeout_seconds

    def capabilities(self) -> tuple[AudioCapability, ...]:
        ffmpeg_ready = tool_available(self.tools.ffmpeg)
        ffprobe_ready = tool_available(self.tools.ffprobe)
        ffmpeg_detail = (
            f"ffmpeg executable: {self.tools.ffmpeg}"
            if ffmpeg_ready
            else f"missing ffmpeg executable: {self.tools.ffmpeg}"
        )
        ffprobe_detail = (
            f"ffprobe executable: {self.tools.ffprobe}"
            if ffprobe_ready
            else f"missing ffprobe executable: {self.tools.ffprobe}"
        )
        return (
            AudioCapability(
                "media.probe",
                CapabilityCategory.PROBE,
                "ffprobe",
                license_expression=_FFMPEG_LICENSE,
                availability=(
                    Availability.AVAILABLE if ffprobe_ready else Availability.MISSING_BINARY
                ),
                detail=ffprobe_detail,
            ),
            AudioCapability(
                "audio.effect.gain.ffmpeg",
                CapabilityCategory.TRANSFORM,
                "ffmpeg-volume",
                license_expression=_FFMPEG_LICENSE,
                output_types=("audio/*",),
                parameter_schema=_GAIN_SCHEMA,
                availability=(
                    Availability.AVAILABLE if ffmpeg_ready else Availability.MISSING_BINARY
                ),
                detail=ffmpeg_detail,
                preview_supported=True,
            ),
            AudioCapability(
                "audio.waveform.read",
                CapabilityCategory.DECODE,
                "mixstudio-wav",
                license_expression="UNKNOWN",
                parameter_schema=_READ_SCHEMA,
                detail="strict RIFF/WAVE decode and waveform peaks",
            ),
            AudioCapability(
                "audio.waveform.write",
                CapabilityCategory.TRANSFORM,
                "mixstudio-wav",
                license_expression="UNKNOWN",
                output_types=("audio/wav",),
                parameter_schema=_WRITE_SCHEMA,
                detail="PCM16 WAV encoder from normalized waveform samples",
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
        if capability_id == "media.probe":
            source = _require_source(source_uri, capability_id)
            path = self.guard.resolve_source(source)
            payload = probe_file(path, self.tools, self.timeout_seconds)
            return CapabilityResult(capability_id, payload)
        if capability_id == "audio.waveform.read":
            source = _require_source(source_uri, capability_id)
            path = self.guard.resolve_source(source)
            points = validate_points(params.get("points", 64))
            payload = read_waveform(path, points)
            return CapabilityResult(
                capability_id,
                payload,
                measurements={
                    "peak": payload["peak"],
                    "rms": payload["rms"],
                    "frameCount": payload["frameCount"],
                },
            )
        if capability_id == "audio.waveform.write":
            if source_uri is not None:
                raise WorkerError("INVALID_REQUEST", f"{capability_id} does not take a source")
            output_uri = _require_string(params.get("output_uri"), "output_uri")
            target = self.guard.resolve_output(output_uri)
            sample_rate = _require_int(params.get("sample_rate"), "sample_rate")
            channels = _require_int(params.get("channels"), "channels")
            samples = params.get("samples")
            if not isinstance(samples, list):
                raise WorkerError("INVALID_REQUEST", "samples must be a JSON array")
            stats = write_wavefile(
                target,
                sample_rate=sample_rate,
                channels=channels,
                samples=samples,
            )
            payload = {"outputUri": output_uri, **stats}
            measurements = {
                "frameCount": stats["frameCount"],
                "peak": stats["peak"],
                "rms": stats["rms"],
                "sha256": stats["sha256"],
            }
            return CapabilityResult(
                capability_id,
                payload,
                artifact_uris=(output_uri,),
                measurements=measurements,
            )
        if capability_id == "audio.effect.gain.ffmpeg":
            source = _require_source(source_uri, capability_id)
            source_path = self.guard.resolve_source(source)
            output_uri = _require_string(params.get("output_uri"), "output_uri")
            target = self.guard.resolve_output(output_uri)
            gain_raw = params.get("gain_db")
            if isinstance(gain_raw, bool) or not isinstance(gain_raw, (int, float)):
                raise ValueError("gain_db must be numeric")
            gain_db = float(gain_raw)
            if not math.isfinite(gain_db) or not -60.0 <= gain_db <= 24.0:
                raise ValueError("gain_db must be between -60 and 24")
            stats = apply_gain(
                source_path,
                target,
                gain_db=gain_db,
                tools=self.tools,
                timeout_seconds=self.timeout_seconds,
            )
            payload = {"outputUri": output_uri, **stats}
            measurements = {
                "gainDb": gain_db,
                "outputPeak": stats["peak"],
                "outputRms": stats["rms"],
                "outputFrameCount": stats["frameCount"],
                "outputSha256": stats["sha256"],
                "outputBytes": stats["bytes"],
            }
            return CapabilityResult(
                capability_id,
                payload,
                artifact_uris=(output_uri,),
                measurements=measurements,
            )
        raise CapabilityNotRegistered(capability_id)


def build_registry(
    guard: PathGuard, tools: ToolConfig, timeout_seconds: float
) -> CapabilityRegistry:
    registry = CapabilityRegistry()
    registry.register(ControlledAudioProvider(guard, tools, timeout_seconds))
    return registry
