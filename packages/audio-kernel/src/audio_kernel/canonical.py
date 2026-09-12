"""Canonicalisation.

Everything entering the kernel is first normalised: fixed sample format, known
decoder, content hash. Analysis is then keyed on the canonical hash, never on
the uploaded file.

This is not pedantry. allin1's own documentation warns that MP3 decoder
differences introduce offsets of tens of milliseconds -- enough to move beat
tracking. If two workers use different decoders, cached artifacts silently
disagree.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from media_core.timeline import CANONICAL_SAMPLE_RATE

PREPROCESSING_VERSION = "canonical_v1"


@dataclass(frozen=True, slots=True)
class CanonicalSpec:
    sample_rate: int = CANONICAL_SAMPLE_RATE
    sample_format: str = "pcm_s24le"
    decoder: str = "ffmpeg"
    preserve_channels: bool = True
    version: str = PREPROCESSING_VERSION


class Canonicaliser(Protocol):
    def canonicalise(self, source_uri: str, spec: CanonicalSpec) -> CanonicalResult: ...


@dataclass(frozen=True, slots=True)
class CanonicalResult:
    uri: str
    content_hash: str
    sample_rate: int
    channels: int
    duration_samples: int
    spec_version: str
