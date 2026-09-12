"""Three-layer measurement semantics (ADR-0004).

v0.4 conflated a model's internal score with a calibrated probability. That is
wrong in two directions:

  * LUFS is a deterministic algorithmic measurement. Dressing it up as
    ``confidence=0.98`` is theatre.
  * A structure model's softmax margin is NOT "83% chance this label is right"
    until it has been calibrated against a held-out set for *this* language.

A concrete counterexample that motivated the split: a beat tracker locked to
half tempo (92 -> 46 BPM) produces an extremely LOW inter-beat variance, so a
variance-derived "confidence" would be high while the answer is flatly wrong.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

VALIDITY_ORDER_DOC = """Ordering used only for the clamp in derive()."""


class Validity(StrEnum):
    VALID = "valid"  # deterministic measurement, definitionally sound
    DERIVED = "derived"  # depends on an upstream estimate
    UNRELIABLE = "unreliable"  # computed, but below usable quality
    FAILED = "failed"  # could not be computed


_VALIDITY_ORDER = {
    Validity.FAILED: 0,
    Validity.UNRELIABLE: 1,
    Validity.DERIVED: 2,
    Validity.VALID: 3,
}


@dataclass(frozen=True, slots=True)
class Measurement:
    value: Any
    validity: Validity
    unit: str | None = None
    # Model-internal output. Never a probability.
    raw_score: float | None = None
    # Only non-null once a calibration model exists for this language/domain.
    calibrated_confidence: float | None = None
    calibration_model: str | None = None
    derived_from: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.calibrated_confidence is not None and self.calibration_model is None:
            raise ValueError(
                "calibrated_confidence requires calibration_model; an "
                "uncalibrated number must stay in raw_score"
            )
        if self.calibrated_confidence is not None and not (
            0.0 <= self.calibrated_confidence <= 1.0
        ):
            raise ValueError("calibrated_confidence must lie in [0, 1]")
        # NB: `derived_from` does NOT by itself preclude VALID. The difference
        # of two deterministic measurements is deterministic -- arithmetic on
        # exact values stays exact. What degrades validity is depending on an
        # ESTIMATE, and derive() enforces that by taking the weakest input.

    # NOTE: there is deliberately no `is_diagnostic_grade` here.
    #
    # "Is this good enough to tell a Burmese songwriter something definitive?"
    # is a DOMAIN judgement with a per-metric threshold. Core answering it was a
    # violation of the platform boundary by the very module that documents it --
    # and the old implementation passed anything with a non-null confidence,
    # including 0.01.
    #
    # The decision now lives in burmese_music.diagnosis.DiagnosticPolicy, whose
    # thresholds are loaded from calibration data rather than typed in.

    @classmethod
    def derive(
        cls,
        value: Any,
        inputs: list[Measurement],
        input_names: tuple[str, ...],
        unit: str | None = None,
        raw_score: float | None = None,
    ) -> Measurement:
        """Build a derived measurement, clamped by its weakest input.

        This is a SAFETY CONSTRAINT, not a combination formula. Two 0.8 inputs
        do not imply a 0.8 output. Real confidence for a derived quantity must
        be calibrated separately against eval data.
        """
        if not inputs:
            raise ValueError("derive() requires at least one input measurement")
        weakest = min(inputs, key=lambda m: _VALIDITY_ORDER[m.validity])
        validity = weakest.validity
        return cls(
            value=value,
            validity=validity,
            unit=unit,
            raw_score=raw_score,
            calibrated_confidence=None,
            derived_from=input_names,
        )
