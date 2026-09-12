"""Optional audio-repair adapters."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from audio_kernel.capabilities import (
    AudioCapability,
    Availability,
    CapabilityCategory,
    CapabilityResult,
)

from ._util import module_status, read_audio, require_source


class NoiseReduceProvider:
    def capabilities(self) -> tuple[AudioCapability, ...]:
        nr_ok, version = module_status("noisereduce")
        sf_ok, _ = module_status("soundfile")
        return (
            AudioCapability(
                "audio.repair.spectral_gate",
                CapabilityCategory.TRANSFORM,
                "noisereduce",
                version,
                "MIT/BSD metadata - verify installed distribution",
                input_types=("audio/*",),
                output_types=("audio/wav",),
                availability=(
                    Availability.AVAILABLE if nr_ok and sf_ok else Availability.MISSING_DEPENDENCY
                ),
                destructive=False,
                preview_supported=True,
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "stationary": {"type": "boolean"},
                        "prop_decrease": {"type": "number", "minimum": 0, "maximum": 1},
                    },
                },
            ),
        )

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult:
        if capability_id != "audio.repair.spectral_gate":
            raise KeyError(capability_id)
        # Parameters are opaque JSON-style values; consumers coerce with float()/int().
        params: dict[str, Any] = dict(parameters or {})
        output_uri = params.get("output_uri")
        if not isinstance(output_uri, str) or not output_uri:
            raise ValueError("output_uri is required")
        path = require_source(source_uri)
        import noisereduce as nr
        import soundfile as sf

        audio, rate = read_audio(path, dtype="float32", always_2d=True)
        # noisereduce expects (channels, frames) for multichannel input while
        # SoundFile returns (frames, channels). Transpose in and back out.
        reduced = nr.reduce_noise(
            y=audio.T,
            sr=rate,
            stationary=bool(params.get("stationary", False)),
            prop_decrease=float(params.get("prop_decrease", 1.0)),
        ).T
        output = Path(output_uri.removeprefix("file://"))
        output.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output), reduced, rate)
        return CapabilityResult(
            capability_id,
            {"output_uri": str(output), "sample_rate": int(rate)},
            artifact_uris=(str(output),),
        )


__all__ = ["NoiseReduceProvider"]
