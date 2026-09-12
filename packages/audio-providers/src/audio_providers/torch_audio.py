"""Optional Torch/Torchaudio primitives that do not require model downloads."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from audio_kernel.capabilities import (
    AudioCapability,
    Availability,
    CapabilityCategory,
    CapabilityResult,
)

from ._util import module_status, read_audio, require_source


class TorchAudioProvider:
    def capabilities(self) -> tuple[AudioCapability, ...]:
        torch_ok, torch_version = module_status("torch")
        ta_ok, ta_version = module_status("torchaudio")
        sf_ok, _ = module_status("soundfile")
        state = (
            Availability.AVAILABLE
            if torch_ok and ta_ok and sf_ok
            else Availability.MISSING_DEPENDENCY
        )
        version = f"torch={torch_version or '?'};torchaudio={ta_version or '?'}"
        return (
            AudioCapability(
                "audio.resample.torchaudio",
                CapabilityCategory.TRANSFORM,
                "torch/torchaudio",
                version,
                "BSD-style",
                output_types=("audio/wav",),
                availability=state,
                parameter_schema={
                    "type": "object",
                    "required": ["output_uri", "output_rate"],
                    "properties": {
                        "output_uri": {"type": "string"},
                        "output_rate": {"type": "integer", "minimum": 8000},
                    },
                },
                detail="model-free torchaudio.functional.resample; SoundFile handles file I/O",
            ),
        )

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult:
        if capability_id != "audio.resample.torchaudio":
            raise KeyError(capability_id)
        params = dict(parameters or {})
        output_uri = params.get("output_uri")
        output_rate = params.get("output_rate")
        if not isinstance(output_uri, str) or not output_uri:
            raise ValueError("output_uri is required")
        if isinstance(output_rate, bool) or not isinstance(output_rate, int) or output_rate < 8000:
            raise ValueError("output_rate must be an integer >= 8000")
        path = require_source(source_uri)
        import soundfile as sf
        import torch
        import torchaudio.functional as F

        audio, input_rate = read_audio(path, dtype="float32", always_2d=True)
        tensor = torch.from_numpy(audio.T.copy())
        rendered = F.resample(tensor, int(input_rate), output_rate)
        output = Path(output_uri.removeprefix("file://"))
        output.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output), rendered.detach().cpu().numpy().T, output_rate)
        return CapabilityResult(
            capability_id,
            {"input_rate": int(input_rate), "output_rate": output_rate, "output_uri": str(output)},
            artifact_uris=(str(output),),
        )


__all__ = ["TorchAudioProvider"]
