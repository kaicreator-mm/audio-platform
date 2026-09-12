"""License-gated Spotify Pedalboard adapter.

Pedalboard is GPLv3 as of the v1.6 design date.  The adapter exists so a local
installation can be used deliberately, but the package is never a default
Audio Platform dependency and every capability advertises ``LICENSE_GATED``.
Callers must explicitly opt in by constructing this provider with
``license_accepted=True``.
"""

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


class PedalboardProvider:
    def __init__(self, *, license_accepted: bool = False) -> None:
        self.license_accepted = license_accepted

    def capabilities(self) -> tuple[AudioCapability, ...]:
        ok, version = module_status("pedalboard")
        state = (
            Availability.AVAILABLE if ok and self.license_accepted else Availability.LICENSE_GATED
        )
        detail = (
            "explicit GPLv3 opt-in accepted"
            if state == Availability.AVAILABLE
            else "Pedalboard is GPLv3; construct provider with license_accepted=True after review"
        )
        ids = (
            "audio.effect.gain",
            "audio.effect.compressor",
            "audio.effect.limiter",
            "audio.effect.highpass",
            "audio.effect.lowpass",
        )
        return tuple(
            AudioCapability(
                capability_id,
                CapabilityCategory.TRANSFORM,
                "pedalboard",
                version,
                "GPL-3.0-only",
                output_types=("audio/wav",),
                availability=state,
                detail=detail,
                destructive=False,
                preview_supported=True,
            )
            for capability_id in ids
        )

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult:
        if not self.license_accepted:
            raise RuntimeError("Pedalboard provider requires explicit GPLv3 opt-in")
        # Parameters are opaque JSON-style values; consumers coerce with float().
        params: dict[str, Any] = dict(parameters or {})
        output_uri = params.get("output_uri")
        if not isinstance(output_uri, str) or not output_uri:
            raise ValueError("output_uri is required")
        path = require_source(source_uri)
        import soundfile as sf
        from pedalboard import Compressor, Gain, HighpassFilter, Limiter, LowpassFilter, Pedalboard

        audio, rate = read_audio(path, dtype="float32", always_2d=True)
        # Pedalboard expects channels x samples.
        audio = audio.T
        if capability_id == "audio.effect.gain":
            plugin = Gain(gain_db=float(params.get("gain_db", 0.0)))
        elif capability_id == "audio.effect.compressor":
            plugin = Compressor(
                threshold_db=float(params.get("threshold_db", -18.0)),
                ratio=float(params.get("ratio", 4.0)),
                attack_ms=float(params.get("attack_ms", 10.0)),
                release_ms=float(params.get("release_ms", 100.0)),
            )
        elif capability_id == "audio.effect.limiter":
            plugin = Limiter(
                threshold_db=float(params.get("threshold_db", -1.0)),
                release_ms=float(params.get("release_ms", 100.0)),
            )
        elif capability_id == "audio.effect.highpass":
            plugin = HighpassFilter(cutoff_frequency_hz=float(params.get("cutoff_hz", 80.0)))
        elif capability_id == "audio.effect.lowpass":
            plugin = LowpassFilter(cutoff_frequency_hz=float(params.get("cutoff_hz", 18000.0)))
        else:
            raise KeyError(capability_id)
        rendered = Pedalboard([plugin])(audio, rate)
        output = Path(output_uri.removeprefix("file://"))
        output.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output), rendered.T, rate)
        return CapabilityResult(
            capability_id,
            {"output_uri": str(output), "sample_rate": int(rate)},
            artifact_uris=(str(output),),
        )


__all__ = ["PedalboardProvider"]
