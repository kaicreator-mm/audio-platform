"""Optional audio-repair adapters."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from audio_kernel.capabilities import (
    AudioCapability,
    AudioNonFiniteError,
    Availability,
    CapabilityCategory,
    CapabilityResult,
)

from ._util import module_status, read_audio, require_source


def _require_finite(audio: Any, *, source: Path, stage: str) -> None:
    """Fail closed when audio at a validated boundary has NaN/Inf samples.

    Checked on decoded input (a FLOAT container can carry NaN/Inf verbatim)
    and on the processed result BEFORE any artifact is written: noisereduce
    3.0.3 returns an all-NaN result for pure-silence input (RuntimeWarning:
    invalid value encountered in divide; LOCAL-07), which sf.write previously
    quantized into a full-scale garbage artifact reported as success. The
    message names the failed check and the observed problem.
    """
    import numpy as np

    total = int(np.size(audio))
    non_finite = total - int(np.count_nonzero(np.isfinite(audio)))
    if non_finite:
        raise AudioNonFiniteError(
            f"non-finite audio rejected: {stage} audio for {source} contains "
            f"{non_finite} of {total} non-finite samples (NaN/Inf); "
            f"check: finite-sample validation at the {stage} boundary "
            f"(known upstream: noisereduce returns all-NaN for pure-silence "
            f"input); no artifact was written"
        )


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
        import numpy as np
        import soundfile as sf

        audio, rate = read_audio(path, dtype="float32", always_2d=True)
        _require_finite(audio, source=path, stage="input")
        # noisereduce 3.0.3 must only ever see 1D signals here. Its chunker
        # treats axis 0 of a 2D array as channels, so (frames, channels)-layout
        # input makes it build a padded chunk of shape
        # (n_frames, chunk_size + 2*padding) - measured 98.6 GiB for 5 s stereo
        # and 1.16 TiB for 60 s (LOCAL-07 MemoryError). Dispatching each
        # channel separately is the recorded working configuration; per-channel
        # results are bit-identical to noisereduce's internal channel loop and
        # keep peak memory bounded by one channel.
        reduced_channels = [
            nr.reduce_noise(
                y=np.ascontiguousarray(audio[:, index]),
                sr=rate,
                stationary=bool(params.get("stationary", False)),
                prop_decrease=float(params.get("prop_decrease", 1.0)),
            )
            for index in range(audio.shape[1])
        ]
        reduced = np.stack(reduced_channels, axis=1)
        _require_finite(reduced, source=path, stage="output")
        output = Path(output_uri.removeprefix("file://"))
        output.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output), reduced, rate)
        return CapabilityResult(
            capability_id,
            {"output_uri": str(output), "sample_rate": int(rate)},
            artifact_uris=(str(output),),
        )


__all__ = ["NoiseReduceProvider"]
