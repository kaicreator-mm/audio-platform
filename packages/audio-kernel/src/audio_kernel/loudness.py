"""Deterministic loudness measurements.

These are the reference case for Validity.VALID: algorithmically defined, no
model, no estimate. They must never be dressed up with a confidence number.
"""

from __future__ import annotations

from typing import Protocol

from media_core.measurement import Measurement, Validity


class LoudnessMeter(Protocol):
    def integrated_lufs(self, canonical_uri: str) -> float: ...
    def true_peak_dbtp(self, canonical_uri: str) -> float: ...
    def loudness_range_lu(self, canonical_uri: str) -> float: ...


def measure_loudness(meter: LoudnessMeter, canonical_uri: str) -> dict[str, Measurement]:
    return {
        "lufs": Measurement(
            value=meter.integrated_lufs(canonical_uri),
            unit="LUFS",
            validity=Validity.VALID,
        ),
        "true_peak": Measurement(
            value=meter.true_peak_dbtp(canonical_uri),
            unit="dBTP",
            validity=Validity.VALID,
        ),
        "loudness_range": Measurement(
            value=meter.loudness_range_lu(canonical_uri),
            unit="LU",
            validity=Validity.VALID,
        ),
    }
