"""Provider registry.

The MECHANISM lives in the platform; the CATALOGUE is registered by verticals.

This is the compromise that keeps two principles alive at once:
  * "platform is extracted, not designed" -- we ship no music-specific or
    dubbing-specific profile names here;
  * we don't rewrite the resolution machinery when a second vertical appears.

Checkpoints iterate faster than architectures, so business code must never name
a model. It names a profile; the profile maps to whatever currently wins the
benchmark.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from media_core import Evidence, EvidenceRequirement, MissingEvidence, content_hash
from media_core.freezing import FrozenMapping, freeze_fields

T = TypeVar("T")
PENDING_BENCHMARK = "PENDING_BENCHMARK"


class ProfileNotRegistered(KeyError):
    pass


class ConflictingBinding(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ProviderBinding:
    profile: str
    implementation: str  # e.g. "audio-separator"
    checkpoint: str  # e.g. "<current benchmark winner>"
    parameters: FrozenMapping | dict[str, Any] = field(default_factory=dict)
    benchmark_evidence: Evidence | None = None
    benchmark_requirement: EvidenceRequirement | None = None

    def __post_init__(self) -> None:
        freeze_fields(self, "parameters")

    @staticmethod
    def candidate_for(
        kind: str,
        profile: str,
        implementation: str,
        checkpoint: str,
        parameters: Mapping[str, Any] | None = None,
    ) -> str:
        """Opaque benchmark identity for the complete resolved binding."""
        return "provider-binding:" + content_hash(
            {
                "schema": "apx.provider-binding-candidate/v1",
                "kind": kind,
                "profile": profile,
                "implementation": implementation,
                "checkpoint": checkpoint,
                "parameters": parameters or {},
            }
        )

    def benchmark_candidate(self, kind: str) -> str:
        return self.candidate_for(
            kind,
            self.profile,
            self.implementation,
            self.checkpoint,
            self.parameters,
        )

    @property
    def is_placeholder(self) -> bool:
        return self.implementation == PENDING_BENCHMARK and self.checkpoint == PENDING_BENCHMARK


class ProfileRegistry(Generic[T]):
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self._bindings: dict[str, ProviderBinding] = {}

    def register(self, binding: ProviderBinding) -> ProviderBinding:
        """Idempotent for an identical binding; loud for a conflicting one.

        Silent overwrite means whichever module imported last wins, and the
        winner depends on import order -- a bug that only shows up in production.
        """
        existing = self._bindings.get(binding.profile)
        if existing is not None and existing != binding:
            raise ConflictingBinding(
                f"{self.kind} profile {binding.profile!r} is already bound to "
                f"{existing.implementation}@{existing.checkpoint}; call "
                f"replace() to change it deliberately"
            )
        if existing is None:
            self._require_exact_benchmark(binding, "registering")
        self._bindings[binding.profile] = binding
        return binding

    def replace(self, binding: ProviderBinding) -> ProviderBinding:
        """Deliberate rebinding after a benchmark picks a new winner.

        Initial placeholders may be registered without evidence. Replacing one
        with a real checkpoint is a capability claim, so the benchmark evidence
        is mandatory at exactly that transition.
        """
        self._require_exact_benchmark(binding, "replacing")
        self._bindings[binding.profile] = binding
        return binding

    def _require_exact_benchmark(self, binding: ProviderBinding, action: str) -> None:
        if binding.is_placeholder:
            return
        context = f"{action} {self.kind} profile {binding.profile!r}"
        if binding.benchmark_requirement is None:
            raise MissingEvidence(
                f"{context}: no exact benchmark requirement supplied; production "
                "bindings must declare spec_id, spec_hash and canonical candidate"
            )
        expected_candidate = binding.benchmark_candidate(self.kind)
        if binding.benchmark_requirement.candidate != expected_candidate:
            raise MissingEvidence(
                f"{context}: benchmark requirement candidate does not match the exact "
                f"registry binding ({binding.benchmark_requirement.candidate!r} != "
                f"{expected_candidate!r})"
            )
        binding.benchmark_requirement.require(binding.benchmark_evidence, context)

    def resolve(self, profile: str) -> ProviderBinding:
        try:
            return self._bindings[profile]
        except KeyError as exc:
            raise ProfileNotRegistered(
                f"no {self.kind} profile named {profile!r}; verticals register "
                f"their own profiles at import time"
            ) from exc

    def profiles(self) -> frozenset[str]:
        return frozenset(self._bindings)
