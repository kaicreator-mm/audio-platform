"""audio-kernel: media-generic audio capability.

BOUNDARY (ADR-0001): no domain vocabulary. Melody, arrangement and song
structure are MUSIC capabilities and live in the vertical -- named honestly,
not disguised as fake generic algorithms.
"""

from .canonical import PREPROCESSING_VERSION, CanonicalResult, CanonicalSpec
from .capabilities import (
    AudioCapability,
    AudioCapabilityProvider,
    Availability,
    CapabilityCategory,
    CapabilityNotRegistered,
    CapabilityRegistry,
    CapabilityResult,
    CapabilityUnavailable,
)
from .estimators import (
    AlignedUnit,
    AlignmentProvider,
    F0Estimator,
    F0Frame,
    F0Track,
    alignment_registry,
    f0_registry,
)
from .loudness import LoudnessMeter, measure_loudness
from .registry import (
    PENDING_BENCHMARK,
    ConflictingBinding,
    ProfileNotRegistered,
    ProfileRegistry,
    ProviderBinding,
)
from .separation import SeparationResult, Separator, separation_registry
from .timebase import (
    TimebaseEscape,
    assert_canonical,
    assert_canonical_indices,
    to_canonical_index,
    to_canonical_span,
)

__all__ = [
    "AudioCapability",
    "AudioCapabilityProvider",
    "Availability",
    "CapabilityCategory",
    "CapabilityNotRegistered",
    "CapabilityRegistry",
    "CapabilityResult",
    "CapabilityUnavailable",
    "assert_canonical_indices",
    "ConflictingBinding",
    "ProfileRegistry",
    "ProviderBinding",
    "PENDING_BENCHMARK",
    "ProfileNotRegistered",
    "ConflictingBinding",
    "CanonicalSpec",
    "CanonicalResult",
    "PREPROCESSING_VERSION",
    "assert_canonical",
    "to_canonical_index",
    "to_canonical_span",
    "TimebaseEscape",
    "SeparationResult",
    "Separator",
    "separation_registry",
    "F0Estimator",
    "F0Frame",
    "F0Track",
    "AlignmentProvider",
    "AlignedUnit",
    "f0_registry",
    "alignment_registry",
    "LoudnessMeter",
    "measure_loudness",
]
