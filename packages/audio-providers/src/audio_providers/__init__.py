"""Third-party audio adapters behind typed Audio Capability contracts."""

from .catalog import capability_report, default_registry
from .ffmpeg import FFmpegLoudnessMeter, FFmpegProvider
from .models import ModelCompatibilityProvider
from .pedalboard import PedalboardProvider
from .repair import NoiseReduceProvider
from .scientific import ScientificAudioProvider
from .torch_audio import TorchAudioProvider

__all__ = [
    "FFmpegLoudnessMeter",
    "FFmpegProvider",
    "ModelCompatibilityProvider",
    "NoiseReduceProvider",
    "PedalboardProvider",
    "ScientificAudioProvider",
    "TorchAudioProvider",
    "capability_report",
    "default_registry",
]
