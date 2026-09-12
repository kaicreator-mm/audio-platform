"""Catalogue submission.

Gate policy: what passes goes into the catalogue, what does not stays in the
user's personal space. The user loses nothing -- the song still exists, still
plays, still downloads, still shares.

The automatic tier judges TECHNICAL admissibility only and must always give a
reason, because those reasons are actionable by the processing layer. The
editorial tier judges by ear and gives no reason, because it cannot give one
that could be argued with.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class SubmissionState(StrEnum):
    NOT_SUBMITTED = "not_submitted"
    SUBMITTED = "submitted"
    TECHNICAL_REVIEW = "technical_review"
    EDITORIAL_REVIEW = "editorial_review"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class GateFinding:
    metric: str
    observed: float
    target: float
    unit: str
    auto_repairable: bool

    def message_key(self) -> str:
        """UI resolves this to Burmese. Wording is 'not yet selected', never
        'failed quality'."""
        return f"gate.{self.metric}"


@dataclass(slots=True)
class CatalogSubmission:
    id: str
    version_id: str
    state: SubmissionState = SubmissionState.NOT_SUBMITTED
    findings: list[GateFinding] = field(default_factory=list)

    @property
    def all_findings_auto_repairable(self) -> bool:
        return bool(self.findings) and all(f.auto_repairable for f in self.findings)
