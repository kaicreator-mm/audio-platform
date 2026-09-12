"""Generation provider contract.

Capability, economics and policy are separate structures: a model selector
should reason over capability, quality, latency and cost. Commercial terms must
not contaminate a technical judgement.

The result types are formal DTOs, not `-> str`. One provider batch request maps
to one ExecutionRecord and N candidates, and each candidate becomes its own
TransformOperation producing its own TrackVersion -- which is exactly what
closes with the single-output DAG invariant.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from media_core import Evidence, ExecutionProvenance, FrozenMapping, freeze_fields


@dataclass(frozen=True, slots=True)
class GenerationCapabilities:
    provider_id: str
    preview_generation: bool = False
    preview_max_seconds: int | None = None
    stems: bool = False
    stem_types: tuple[str, ...] = field(default_factory=tuple)
    section_regeneration: bool = False
    continuation: bool = False
    seed: bool = False
    tempo_control: bool = False
    key_control: bool = False
    max_duration_seconds: int | None = None
    verified_by_spike: Evidence | None = None

    @property
    def supports_local_refinement(self) -> bool:
        """Whether a refinement can be done WITHOUT another generation call.

        Deliberately not `supports_cheap_refinement`: section regeneration is
        still a generation call, so it is not cheap. Only stems permit
        'make the vocal louder' as a mix parameter. Cost is the cost planner's
        job, not a boolean's.
        """
        return self.stems


@dataclass(frozen=True, slots=True)
class ProviderEconomics:
    provider_id: str
    cost_per_generation_usd: float
    typical_latency_seconds: float
    rate_limit_rpm: int | None = None


@dataclass(frozen=True, slots=True)
class ProviderPolicy:
    provider_id: str
    commercial_use: bool
    output_rights_profile: str
    territory_restrictions: tuple[str, ...] = field(default_factory=tuple)
    content_restrictions: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    prompt: str
    candidates: int = 1
    duration_seconds: float | None = None
    preview: bool = False
    seed: int | None = None
    tempo_bpm: float | None = None
    key: str | None = None
    continue_from_asset: str | None = None
    section: str | None = None
    parameters: FrozenMapping | dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.candidates < 1:
            raise ValueError("candidates must be >= 1")
        freeze_fields(self, "parameters")


@dataclass(frozen=True, slots=True)
class GeneratedAsset:
    uri: str
    content_hash: str
    role: str  # audio.master | music.stem.drums | ...
    sample_rate: int
    duration_samples: int

    def __post_init__(self) -> None:
        if not self.uri or not self.content_hash or not self.role:
            raise ValueError("generated assets require uri, content_hash and role")
        if self.sample_rate <= 0 or self.duration_samples <= 0:
            raise ValueError("generated asset sample_rate and duration_samples must be positive")


@dataclass(frozen=True, slots=True)
class GenerationCandidate:
    """Becomes exactly one TransformOperation and one TrackVersion."""

    index: int
    assets: tuple[GeneratedAsset, ...]

    def __post_init__(self) -> None:
        if self.index < 0:
            raise ValueError("candidate index must be non-negative")
        if not self.assets:
            raise ValueError("a generation candidate must carry at least one asset")
        roles = [a.role for a in self.assets]
        if len(roles) != len(set(roles)):
            raise ValueError(f"duplicate generated asset roles in candidate {self.index}: {roles}")

    def asset_for(self, role: str) -> GeneratedAsset | None:
        return next((a for a in self.assets if a.role == role), None)


@dataclass(frozen=True, slots=True)
class GenerationResult:
    """One request, one execution record, N candidates."""

    candidates: tuple[GenerationCandidate, ...]
    provenance: ExecutionProvenance
    cost_usd: float | None = None

    def __post_init__(self) -> None:
        if not self.candidates:
            raise ValueError("a generation result must carry at least one candidate")
        indices = [c.index for c in self.candidates]
        if len(indices) != len(set(indices)):
            raise ValueError(f"duplicate candidate indices: {indices}")


class GenerationProvider(Protocol):
    capabilities: GenerationCapabilities
    economics: ProviderEconomics
    policy: ProviderPolicy

    def generate(self, request: GenerationRequest) -> GenerationResult: ...
