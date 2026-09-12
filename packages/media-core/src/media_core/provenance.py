"""Reproducibility records.

`DeterministicReplay` over-promised. DSP is bit-exact; GPU inference generally
is not, and the product doc already conceded "as reproducible as possible".
Encoding that as `reproducible=True` re-introduced the over-claim in code.

So reproducibility is a spectrum with an explicit level, and external generation
is provenance-only by construction.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from .freezing import FrozenMapping, freeze_fields


class Reproducibility(StrEnum):
    EXACT = "exact"  # deterministic DSP
    TOLERANCE = "tolerance"  # GPU inference: equal within a bound
    NON_DETERMINISTIC = "non_deterministic"  # external generation


@dataclass(frozen=True, slots=True)
class ReproducibilityRecord:
    input_hash: str
    algorithm_version: str
    output_hash: str
    level: Reproducibility
    tolerance: float | None = None
    parameters: FrozenMapping | dict[str, Any] = field(default_factory=dict)
    dependency_versions: FrozenMapping | dict[str, str] = field(default_factory=dict)
    model_weight_hash: str | None = None

    def __post_init__(self) -> None:
        if self.level is Reproducibility.TOLERANCE and self.tolerance is None:
            raise ValueError("TOLERANCE requires an explicit tolerance bound")
        freeze_fields(self, "parameters", "dependency_versions")


@dataclass(frozen=True, slots=True)
class ExecutionProvenance:
    """External calls: proves how output was produced, not that it can recur."""

    provider: str
    provider_model: str
    request_id: str
    timestamp: str
    output_hash: str
    prompt: str | None = None
    model_revision: str | None = None
    seed: int | None = None
    parameters: FrozenMapping | dict[str, Any] = field(default_factory=dict)
    level: Reproducibility = Reproducibility.NON_DETERMINISTIC

    def __post_init__(self) -> None:
        freeze_fields(self, "parameters")
