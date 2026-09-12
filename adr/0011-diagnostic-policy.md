# ADR-0011: One gate for what may be said definitively

Status: accepted
Supersedes part of ADR-0004

## Context

Two bugs with one root.

**`Measurement.is_diagnostic_grade` lived in core.** "Is this good enough to
tell a Burmese songwriter something definitive?" is a domain judgement with a
per-metric threshold — a boundary violation committed by the module documenting
the boundary. It also returned `True` for any non-null confidence, including
0.01.

**`compare()` gated on the target alone.** With a `VALID` target and an
`UNRELIABLE` reference, the user was told "you are exactly 4.2 dB below the
reference" on the strength of a number that meant nothing.

And the two disagreed with each other: a calibrated `DERIVED` value was
diagnostic-grade to `Measurement` and never definitive to `Gap`.

## Decision

One gate: `burmese_music.diagnosis.DiagnosticPolicy`, with per-metric thresholds
**loaded from calibration data**. Thresholds are a data product — a hardcoded
0.80 would repeat the mistake the QC layer already avoids.

`Gap` holds `observed`, `reference` and `delta` as Measurements. The delta is
built with `Measurement.derive()` from **both** sides, so an unreliable
reference clamps it. `may_be_phrased_definitively()` requires both sides to
clear the policy.

`DiagnosticPolicy.phase_one()` encodes the pre-calibration posture: deterministic
measurements speak, everything derived is advisory.

## A correction to derive()

`derived_from` does not by itself preclude `VALID`. The difference of two
deterministic measurements is deterministic — exact arithmetic on exact values
stays exact. What degrades validity is depending on an *estimate*, which the
weakest-input clamp already expresses.

The delta is not itself put through the policy: `derive()` refuses to invent a
combined confidence (the clamp is a safety constraint, not a formula), so a
derived delta never carries one. Its contribution is its validity.
