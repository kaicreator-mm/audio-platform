from __future__ import annotations

from audio_kernel.capabilities import CapabilityRegistry

from .ffmpeg import FFmpegProvider
from .models import ModelCompatibilityProvider
from .repair import NoiseReduceProvider
from .scientific import ScientificAudioProvider
from .torch_audio import TorchAudioProvider


def default_registry() -> CapabilityRegistry:
    """Return the safe default capability catalogue.

    License-gated Pedalboard/Essentia execution is deliberately not registered
    as an enabled provider. Essentia still appears through the compatibility
    descriptor so operators can see why it is unavailable.
    """

    registry = CapabilityRegistry()
    registry.register(FFmpegProvider())
    registry.register(ScientificAudioProvider())
    registry.register(NoiseReduceProvider())
    registry.register(TorchAudioProvider())
    registry.register(ModelCompatibilityProvider())
    return registry


def capability_report() -> tuple[dict[str, object], ...]:
    rows = []
    for item in default_registry().list():
        rows.append(
            {
                "capability_id": item.capability_id,
                "category": item.category.value,
                "provider": item.provider,
                "provider_version": item.provider_version,
                "license": item.license_expression,
                "availability": item.availability.value,
                "deterministic": item.deterministic,
                "detail": item.detail,
            }
        )
    return tuple(rows)


__all__ = ["capability_report", "default_registry"]
