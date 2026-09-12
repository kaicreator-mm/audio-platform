"""Thresholds are a DATA PRODUCT, not code.

Measurement code can be generated. Threshold values cannot -- an invented cutoff
will quietly discard good material and nobody will ever find out.

Cold start: the first ~200 items are MEASURED BUT NOT REJECTED, reviewed by
hand, and the human labels then determine which metrics actually correlate with
being unusable. Percentile cutoffs are a bootstrap device only; the real targets
are FRR and FAR.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from media_core import (
    Evidence,
    EvidenceRequirement,
    FrozenMapping,
    MissingEvidence,
    freeze_fields,
)


class Verdict(StrEnum):
    REJECT = "reject"  # clearly broken
    SUSPECT = "suspect"  # flag for review
    PASS = "pass"  # goes to human ears


class RootCause(StrEnum):
    """A single false reject must NOT widen a threshold. Classify first."""

    EXTRACTOR_ERROR = "extractor_error"  # fix the extractor
    GENRE_SPECIFIC = "genre_specific"  # add a branch, not a global change
    THRESHOLD_TOO_STRICT = "threshold_too_strict"  # the only case that moves a threshold
    ANNOTATION_DISAGREEMENT = "annotation_disagreement"
    EDGE_CASE = "edge_case"


@dataclass(frozen=True, slots=True)
class Calibration:
    """Deep-frozen for the same reason as DiagnosticPolicy: a threshold that can
    be edited in place is not a data product."""

    version: str
    source_evidence: Evidence
    sample_size: int
    source_requirement: EvidenceRequirement | None = None
    thresholds: FrozenMapping | dict[str, dict[str, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        freeze_fields(self, "thresholds")
        if self.source_requirement is None:
            raise MissingEvidence(
                f"calibration {self.version}: no exact source Evidence requirement supplied"
            )
        self.source_requirement.require(self.source_evidence, f"calibration {self.version}")
        if self.sample_size < 1:
            raise ValueError("calibration sample_size must be >= 1")

    @classmethod
    def load(cls, path: Path) -> Calibration:
        data = json.loads(Path(path).read_text())
        ev = data.get("source_evidence")
        if isinstance(ev, dict):
            data["source_evidence"] = Evidence(**ev)
        requirement = data.get("source_requirement")
        if isinstance(requirement, dict):
            data["source_requirement"] = EvidenceRequirement(**requirement)
        return cls(**data)

    @property
    def is_bootstrap(self) -> bool:
        """True while thresholds are percentile-derived rather than FRR/FAR-tuned."""
        return self.sample_size < 200


# Asymmetric tolerance: a false accept is caught by human ears in minutes; a
# false reject is invisible forever. Tune FRR towards zero, tolerate high FAR.
TARGET_FALSE_REJECT_RATE = 0.01
ACCEPTABLE_FALSE_ACCEPT_RATE = 0.20

# Everything rejected is retained, never deleted -- monthly sampling of the
# reject pool is the only way false rejects are ever discovered.
REJECT_POOL_RETENTION_DAYS = None  # None == indefinite
MONTHLY_REJECT_AUDIT_SAMPLE = 20
