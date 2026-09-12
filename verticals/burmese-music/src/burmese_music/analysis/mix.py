"""Mix analysis -- phase 1.

The only layer that ships as fully diagnostic on day one: loudness, peak and
dynamic range are algorithmically defined, so they carry Validity.VALID and no
confidence theatre.

Vocal balance is different. It is derived from separation, so it is advisory
until a calibration model exists -- and the separation checkpoint itself is
still PENDING_BENCHMARK.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from audio_kernel import LoudnessMeter, ProviderBinding, measure_loudness
from media_core import Measurement, Validity, declare

ARTIFACT_MIX = declare("music.artifact.mix")


@dataclass(frozen=True, slots=True)
class MixResult:
    measurements: dict[str, Measurement]

    def get(self, key: str) -> Measurement | None:
        return self.measurements.get(key)


class StemProvider(Protocol):
    """`instrumental` is deliberately its own method, not `stem("other")`.

    With Demucs-style four-stem separation the instrumental is
    drums + bass + other, NOT the `other` stem. Treating them as equal is a
    systematic error, not a rounding one: three stems at -3 dB sum to roughly
    +1.77 dB, so `vocal - other` reports +3 dB where the true ratio is about
    -1.77 dB. A ~4.8 dB error is enough to turn "the vocal is buried" into
    "the vocal is too loud".
    """

    def vocal_rms_db(self, canonical_uri: str, binding: ProviderBinding) -> float: ...

    def instrumental_rms_db(self, canonical_uri: str, binding: ProviderBinding) -> float:
        """Energy of the summed non-vocal stems, not of a single stem."""
        ...


class MixAnalyzer:
    """Composes deterministic loudness with separation-derived balance."""

    def __init__(self, meter: LoudnessMeter, stems: StemProvider | None = None) -> None:
        self._meter = meter
        self._stems = stems

    def analyse(
        self, canonical_uri: str, separation_binding: ProviderBinding | None = None
    ) -> MixResult:
        out = dict(measure_loudness(self._meter, canonical_uri))

        if self._stems is not None and separation_binding is not None:
            vocal = self._stems.vocal_rms_db(canonical_uri, separation_binding)
            inst = self._stems.instrumental_rms_db(canonical_uri, separation_binding)
            # Deliberately built via derive(), so the separation dependency is
            # recorded and the validity is clamped by its weakest input.
            sep_quality = Measurement(
                value=separation_binding.checkpoint,
                validity=Validity.DERIVED,
                derived_from=("separation",),
            )
            out["vocal_to_inst_db"] = Measurement.derive(
                value=vocal - inst,
                inputs=[sep_quality],
                input_names=("separation",),
                unit="dB",
            )
        return MixResult(measurements=out)


def sum_stem_db(stem_dbs: list[float]) -> float:
    """Combine independent stem levels in the power domain.

    Provided so no adapter reimplements it wrongly. Incoherent summing is an
    approximation -- phase matters -- but it is far closer than picking one stem
    and calling it the instrumental.
    """
    import math

    if not stem_dbs:
        raise ValueError("no stems supplied")
    total = sum(10 ** (db / 10) for db in stem_dbs)
    return 10 * math.log10(total)
