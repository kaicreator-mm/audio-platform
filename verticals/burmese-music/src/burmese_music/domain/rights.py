"""Rights.

Three performer licences are kept strictly apart. A performer consenting to a
release has NOT consented to being training data, and neither implies consent
to synthesise their voice for new content.

Merging them would turn the "performer network -> data asset" moat into rights
debt from day one.

Note the phasing asymmetry (ADR-0007): whether the CODE implements cloning is
gated on the phase-0 spike, but the CONTRACT LANGUAGE must be in the very first
performer agreement. Retrofitting consent is near-impossible and repricing is
punitive.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum


class RightsKind(StrEnum):
    COMPOSITION = "composition"
    LYRICS = "lyrics"
    MASTER = "master"
    PERFORMER = "performer"
    AI_PROVIDER_OUTPUT = "ai_provider_output"


class PerformerLicenceKind(StrEnum):
    PERFORMANCE = "performance_license"  # release this work
    DATASET = "dataset_consent"  # use recording as training data
    CLONE = "clone_license"  # synthesise this voice for new content


@dataclass(frozen=True, slots=True)
class RightsGrant:
    id: str
    kind: RightsKind
    subject_type: str  # song | version | master | performance | composition
    subject_id: str
    granted_by: str
    accepted_at: str | None = None  # explicit acceptance; never implied by a gate pass

    @property
    def is_effective(self) -> bool:
        return self.accepted_at is not None


@dataclass(slots=True)
class PerformerLicence:
    """Deliberately narrow by default -- the reason is the relationship, not the law.

    If a performer discovers their voice on two hundred tracks they have never
    heard, the contract being airtight will not save the relationship. In a
    scene this size, word travels.
    """

    id: str
    performer_id: str
    kind: PerformerLicenceKind
    scope: str  # which projects
    valid_from: date
    valid_until: date | None = None
    revocable: bool = True
    per_use_notification: bool = True
    approval_of_output: bool = True  # performer may veto a finished piece
    survives_relationship_end: bool = False
    territories: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.scope or self.scope.strip() != self.scope:
            raise ValueError(
                "PerformerLicence.scope must be one non-empty project identifier "
                "without surrounding whitespace"
            )

    def covers(self, kind: PerformerLicenceKind, on: date, project_id: str) -> bool:
        if self.kind is not kind:
            return False
        if self.scope != project_id:
            return False
        if on < self.valid_from:
            return False
        return self.valid_until is None or on <= self.valid_until


def dry_vocal_retention(licences: list[PerformerLicence]) -> str:
    """Retention is decided by consent, and storage must be PHYSICALLY isolated
    by these tiers -- a boolean column is not enough."""
    kinds = {lic.kind for lic in licences}
    if PerformerLicenceKind.DATASET in kinds:
        return "training_pool"
    if PerformerLicenceKind.PERFORMANCE in kinds:
        return "production_only"
    return "quarantine"
