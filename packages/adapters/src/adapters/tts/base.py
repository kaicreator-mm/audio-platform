"""Synthetic voice: technical adapter only.

Everything about WHETHER a synthetic voice may be used -- eval gates, rights,
use-case policy -- is product policy belonging to a vertical, not to a shared
adapter. It previously lived here, which quietly made the platform hold a
domain decision again.

What remains is the contract: who the provider is, what it can do, and how to
call it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class VoiceMode(StrEnum):
    GENERIC_TTS = "generic_tts"  # no individual consent needed
    CLONE = "clone"  # a named person: separate consent regime


@dataclass(frozen=True, slots=True)
class SyntheticVoiceBinding:
    provider_id: str
    model: str
    checkpoint: str
    mode: VoiceMode


@dataclass(frozen=True, slots=True)
class SyntheticVoiceRequest:
    text: str
    voice_id: str
    language: str
    project_id: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.project_id, str)
            or not self.project_id
            or self.project_id.strip() != self.project_id
        ):
            raise ValueError(
                "SyntheticVoiceRequest.project_id must be a non-empty string without "
                "surrounding whitespace"
            )


@dataclass(frozen=True, slots=True)
class SyntheticVoiceResult:
    asset_uri: str
    content_hash: str
    binding: SyntheticVoiceBinding


class SyntheticVoiceProvider(Protocol):
    """The complete binding is inspectable before any external side effect."""

    binding: SyntheticVoiceBinding

    def synthesise(self, request: SyntheticVoiceRequest) -> SyntheticVoiceResult: ...
