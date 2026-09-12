"""Model-heavy provider compatibility descriptors.

Only adapters that can be loaded without downloading weights are implemented in
this baseline.  Model execution is intentionally fail-closed until the local
validation pack records a usable checkpoint and benchmark evidence.
"""

from __future__ import annotations

from collections.abc import Mapping

from audio_kernel.capabilities import (
    AudioCapability,
    Availability,
    CapabilityCategory,
    CapabilityResult,
)

from ._util import module_status


class ModelCompatibilityProvider:
    def capabilities(self) -> tuple[AudioCapability, ...]:
        demucs_ok, demucs_version = module_status("demucs")
        torch_ok, torch_version = module_status("torch")
        torchaudio_ok, torchaudio_version = module_status("torchaudio")
        basic_ok, basic_version = module_status("basic_pitch")
        crepe_ok, crepe_version = module_status("torchcrepe")
        allin1_ok, allin1_version = module_status("allin1")
        essentia_ok, essentia_version = module_status("essentia")
        return (
            AudioCapability(
                "audio.separation.demucs",
                CapabilityCategory.MODEL,
                "demucs",
                demucs_version,
                "MIT (code); model terms must be checked",
                availability=Availability.REQUIRES_MODEL
                if demucs_ok
                else Availability.MISSING_DEPENDENCY,
                deterministic=False,
                detail="upstream Meta repository archived; checkpoint/download benchmark required",
            ),
            AudioCapability(
                "audio.pitch.torchcrepe",
                CapabilityCategory.MODEL,
                "torchcrepe",
                crepe_version,
                "MIT",
                availability=Availability.REQUIRES_MODEL
                if crepe_ok
                else Availability.MISSING_DEPENDENCY,
                deterministic=False,
                detail="F0 benchmark required before production profile binding",
            ),
            AudioCapability(
                "audio.transcription.basic_pitch",
                CapabilityCategory.MODEL,
                "basic-pitch",
                basic_version,
                "Apache-2.0 (code); validate model/runtime dependencies",
                availability=Availability.REQUIRES_MODEL
                if basic_ok
                else Availability.MISSING_DEPENDENCY,
                deterministic=False,
            ),
            AudioCapability(
                "music.structure.allin1",
                CapabilityCategory.MODEL,
                "all-in-one",
                allin1_version,
                "MIT (code); validate transitive models",
                availability=Availability.REQUIRES_MODEL
                if allin1_ok
                else Availability.MISSING_DEPENDENCY,
                deterministic=False,
            ),
            AudioCapability(
                "audio.analysis.essentia",
                CapabilityCategory.ANALYZE,
                "essentia",
                essentia_version,
                "AGPL-3.0-or-later / commercial",
                availability=Availability.LICENSE_GATED,
                detail="license decision required before bundled/default production use",
            ),
            AudioCapability(
                "audio.tensor.torch",
                CapabilityCategory.ANALYZE,
                "torch",
                torch_version,
                "BSD-style",
                availability=Availability.AVAILABLE
                if torch_ok
                else Availability.MISSING_DEPENDENCY,
            ),
            AudioCapability(
                "audio.io.torchaudio",
                CapabilityCategory.ANALYZE,
                "torchaudio",
                torchaudio_version,
                "BSD-style; pretrained models may carry separate terms",
                availability=Availability.AVAILABLE
                if torchaudio_ok
                else Availability.MISSING_DEPENDENCY,
            ),
        )

    def execute(
        self,
        capability_id: str,
        *,
        source_uri: str | None = None,
        parameters: Mapping[str, object] | None = None,
    ) -> CapabilityResult:
        # The compatibility provider never downloads weights or guesses model
        # checkpoints. Local validation tasks promote a validated concrete
        # provider later.
        raise RuntimeError(
            f"{capability_id} is a compatibility descriptor only; run the local "
            "model-validation task"
        )


__all__ = ["ModelCompatibilityProvider"]
