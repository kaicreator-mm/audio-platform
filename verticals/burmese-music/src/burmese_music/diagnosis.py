"""Diagnosis: the single place that decides what may be said definitively.

Two bugs are fixed here at once.

1. `Measurement.is_diagnostic_grade` used to live in core and returned True for
   any non-null confidence, including 0.01. Worse, it was a domain judgement in
   the platform -- the boundary violated by the module that documents it.

2. `compare()` copied only the TARGET's validity into the gap. With an
   unreliable reference and a valid target, the user was told "you are exactly
   X below the reference" on the strength of a number that meant nothing.

There is now exactly one gate. A gap is derived from BOTH measurements, and the
policy owning the thresholds is loaded from calibration data -- because
thresholds are a data product, the same rule the QC layer already follows. A
hardcoded 0.80 would repeat the mistake it was written to prevent.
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
    Measurement,
    MissingEvidence,
    Validity,
    freeze_fields,
)

from .fingerprint import Fingerprint


class Repairability(StrEnum):
    """Can it be fixed."""

    AUTOMATIC = "automatic"
    ASSISTED = "assisted"
    REGENERATION_REQUIRED = "regeneration_required"
    RECORDING_REQUIRED = "recording_required"
    UNSUPPORTED = "unsupported"


class Action(StrEnum):
    """How to fix it."""

    MIX_PARAM = "mix_param"
    MELODY_EDIT = "melody_edit"
    STRUCTURE_EDIT = "structure_edit"
    REGENERATE_SECTION = "regenerate_section"
    RE_RECORD = "re_record"


class SchemaMismatch(ValueError):
    pass


class UnitMismatch(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class DiagnosticPolicy:
    """Per-metric thresholds, and which metrics may speak at all.

    Deep-frozen: thresholds are a data product, so a policy whose numbers can be
    edited in place is not a policy.
    """

    version: str
    source_evidence: Evidence | None = None
    source_requirement: EvidenceRequirement | None = None
    min_confidence: FrozenMapping | dict[str, float] = field(default_factory=dict)
    # Being exactly measurable is not the same as being worth telling a user.
    # Spectral centroid is deterministic; that is no reason to tell a songwriter
    # their song is wrong because of it. A new deterministic metric must not
    # become definitive merely because an agent added it to the fingerprint.
    allowed_metrics: tuple[str, ...] = ()
    default_min_confidence: float = 1.01  # unreachable => nothing passes by default

    def __post_init__(self) -> None:
        freeze_fields(self, "min_confidence")
        if self.min_confidence:
            if self.source_requirement is None:
                raise MissingEvidence(
                    f"diagnostic policy {self.version}: no exact source Evidence "
                    "requirement supplied"
                )
            self.source_requirement.require(
                self.source_evidence,
                f"diagnostic policy {self.version}",
            )

    @classmethod
    def load(cls, path: Path) -> DiagnosticPolicy:
        data = json.loads(Path(path).read_text())
        data["allowed_metrics"] = tuple(data.get("allowed_metrics", ()))
        ev = data.get("source_evidence")
        if isinstance(ev, dict):
            data["source_evidence"] = Evidence(**ev)
        requirement = data.get("source_requirement")
        if isinstance(requirement, dict):
            data["source_requirement"] = EvidenceRequirement(**requirement)
        return cls(**data)

    @classmethod
    def phase_one(cls) -> DiagnosticPolicy:
        """Before any calibration exists: deterministic measurements speak,
        everything derived is advisory, and only the standardised loudness
        metrics are on the whitelist."""
        return cls(
            version="phase1-uncalibrated",
            source_evidence=None,
            allowed_metrics=("mix.lufs", "mix.true_peak", "mix.loudness_range"),
        )

    def permits(self, m: Measurement, metric_path: str) -> bool:
        if self.allowed_metrics and metric_path not in self.allowed_metrics:
            return False
        if m.validity is Validity.VALID:
            return True
        if m.validity is not Validity.DERIVED:
            return False
        if m.calibrated_confidence is None:
            return False
        threshold = self.min_confidence.get(metric_path, self.default_min_confidence)
        return m.calibrated_confidence >= threshold


@dataclass(frozen=True, slots=True)
class Gap:
    layer: str
    metric: str
    observed: Measurement
    reference: Measurement
    delta: Measurement
    repairability: Repairability
    recommended_action: Action

    @property
    def path(self) -> str:
        return f"{self.layer}.{self.metric}"

    @property
    def value(self) -> float:
        return float(self.delta.value)

    def may_be_phrased_definitively(self, policy: DiagnosticPolicy) -> bool:
        """The single gate.

        BOTH sides must clear the policy -- the earlier bug was gating on the
        target alone, so an unreliable reference still produced "you are exactly
        X below".

        The delta is not put through the policy itself: `derive()` deliberately
        refuses to invent a combined confidence (the clamp is a safety
        constraint, not a formula), so a derived delta never carries one. Its
        contribution is its VALIDITY, which the clamp guarantees is no better
        than the weaker input.
        """
        return (
            policy.permits(self.observed, self.path)
            and policy.permits(self.reference, self.path)
            and self.delta.validity in (Validity.VALID, Validity.DERIVED)
        )


_LAYER_RULES: tuple[tuple[str, Repairability, Action], ...] = (
    ("mix", Repairability.AUTOMATIC, Action.MIX_PARAM),
    ("structure", Repairability.ASSISTED, Action.STRUCTURE_EDIT),
    ("arrangement", Repairability.REGENERATION_REQUIRED, Action.REGENERATE_SECTION),
    ("melody", Repairability.ASSISTED, Action.MELODY_EDIT),
)


def compare(target: Fingerprint, reference: Fingerprint) -> list[Gap]:
    if not target.comparable_with(reference):
        raise SchemaMismatch(
            "fingerprints came from different schema or preprocessing versions; "
            "re-analyse the reference before comparing"
        )
    gaps: list[Gap] = []
    for layer, repair, action in _LAYER_RULES:
        t_layer, r_layer = target.layer(layer), reference.layer(layer)
        for metric, obs in t_layer.items():
            ref = r_layer.get(metric)
            if ref is None:
                continue
            if not isinstance(obs.value, (int, float)) or not isinstance(ref.value, (int, float)):
                continue
            comparable, _reason = target.metric_comparable_with(reference, layer, metric)
            if not comparable:
                # A metric with missing or incompatible provenance is not a gap;
                # subtracting it would create precision out of two numbers that
                # are not on the same measurement scale. Other metrics can still
                # be compared, so skip rather than abort the whole report.
                continue
            if obs.unit != ref.unit:
                # -10 LUFS minus -12 dB is not 2 of anything.
                raise UnitMismatch(
                    f"{metric}: observed is in {obs.unit!r} but the reference is in {ref.unit!r}"
                )
            delta = Measurement.derive(
                value=float(obs.value) - float(ref.value),
                inputs=[obs, ref],  # BOTH sides constrain the result
                input_names=(f"{metric}.observed", f"{metric}.reference"),
                unit=obs.unit,
            )
            gaps.append(
                Gap(
                    layer=layer,
                    metric=metric,
                    observed=obs,
                    reference=ref,
                    delta=delta,
                    repairability=repair,
                    recommended_action=action,
                )
            )
    return gaps


def amateur_actionable(gaps: list[Gap]) -> list[Gap]:
    """Amateur mode touches only what the processing layer can fix outright."""
    return [g for g in gaps if g.repairability is Repairability.AUTOMATIC]


def definitive(gaps: list[Gap], policy: DiagnosticPolicy) -> list[Gap]:
    """What the LLM is allowed to phrase as a conclusion rather than a hint."""
    return [g for g in gaps if g.may_be_phrased_definitively(policy)]
