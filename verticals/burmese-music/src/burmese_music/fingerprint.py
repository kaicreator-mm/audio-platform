"""Fingerprint: the only surviving evidence once reference audio is deleted.

Two problems with the previous version.

**Provenance was layer-level.** `extractor_versions` mapped a LAYER to one
extractor, but a layer holds metrics from different extractors: LUFS comes from
a loudness meter, vocal balance from a separator. Adding the second overwrote
the first, so the fingerprint ended up claiming the separator computed LUFS.
Provenance that is wrong is worse than provenance that is missing.

**Comparability was schema-level.** Two structure measurements from different
model checkpoints compared happily. For ordinary uploads that is recoverable --
re-analyse. For references it is not: the audio is gone and the fingerprint is
all there is. But requiring every extractor to match exactly would strand every
old reference the moment anything is upgraded.

So compatibility is decided **per metric**, by family.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from media_core import FrozenMapping, Measurement, freeze_fields

SCHEMA_VERSION = "1.0"


class Compatibility(StrEnum):
    STABLE = "stable"  # standardised; any conforming extractor agrees
    REQUIRES_CALIBRATION = "requires_calibration"  # comparable within a family
    INCOMPATIBLE = "incompatible"  # never compare across extractors


@dataclass(frozen=True, slots=True)
class MetricCompatibility:
    """How far a fully-qualified fingerprint metric travels across extractor changes."""

    path: str
    family: str
    compatibility: Compatibility


# Phase-1 policy. Loudness is defined by a standard, so any conforming meter
# agrees. Structure timings shift with the model. Vocal balance depends entirely
# on which separator produced the stems, so it never crosses.
_POLICY: dict[str, MetricCompatibility] = {
    m.path: m
    for m in (
        MetricCompatibility("mix.lufs", "itu-r-bs1770", Compatibility.STABLE),
        MetricCompatibility("mix.true_peak", "itu-r-bs1770", Compatibility.STABLE),
        MetricCompatibility("mix.loudness_range", "itu-r-bs1770", Compatibility.STABLE),
        MetricCompatibility("mix.vocal_to_inst_db", "separation", Compatibility.INCOMPATIBLE),
        MetricCompatibility(
            "structure.time_to_chorus", "structure", Compatibility.REQUIRES_CALIBRATION
        ),
    )
}


def compatibility_of(path: str) -> MetricCompatibility:
    return _POLICY.get(path, MetricCompatibility(path, "unknown", Compatibility.INCOMPATIBLE))


@dataclass(frozen=True, slots=True)
class MetricProvenance:
    """Per-metric, because per-layer loses information."""

    extractor: str
    model_weight_hash: str = ""
    artifact_ref: str = ""


@dataclass(frozen=True, slots=True)
class FingerprintProvenance:
    input_audio_hash: str
    preprocessing_version: str
    # keyed by "layer.metric", e.g. "mix.lufs"
    metric_extractors: FrozenMapping | dict[str, str]
    metric_weight_hashes: FrozenMapping | dict[str, str]
    extractor_config_hash: str
    computed_at: str
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        freeze_fields(self, "metric_extractors", "metric_weight_hashes")

    def extractor_for(self, path: str) -> str | None:
        return self.metric_extractors.get(path)


@dataclass(frozen=True, slots=True)
class Fingerprint:
    provenance: FingerprintProvenance
    mix: FrozenMapping | dict[str, Measurement] = field(default_factory=dict)
    structure: FrozenMapping | dict[str, Measurement] = field(default_factory=dict)
    arrangement: FrozenMapping | dict[str, Measurement] = field(default_factory=dict)
    melody: FrozenMapping | dict[str, Measurement] = field(default_factory=dict)

    def layer(self, name: str) -> dict[str, Measurement]:
        return dict(getattr(self, name))

    def comparable_with(self, other: Fingerprint) -> bool:
        """Run-level compatibility only. Per metric, use `metric_comparable_with`."""
        return (
            self.provenance.schema_version == other.provenance.schema_version
            and self.provenance.preprocessing_version == other.provenance.preprocessing_version
        )

    def metric_comparable_with(
        self, other: Fingerprint, layer: str, metric: str
    ) -> tuple[bool, str]:
        """Returns (comparable, reason)."""
        if not self.comparable_with(other):
            return False, "different schema or preprocessing version"
        path = f"{layer}.{metric}"
        mine = self.provenance.extractor_for(path)
        theirs = other.provenance.extractor_for(path)
        rule = compatibility_of(path)
        if mine is None or theirs is None:
            return False, f"{path} is missing extractor provenance"
        if mine == theirs:
            return True, "same extractor"
        if rule.compatibility is Compatibility.STABLE:
            return True, f"standardised family {rule.family}"
        if rule.compatibility is Compatibility.REQUIRES_CALIBRATION:
            return False, (
                f"{metric} was produced by {mine} and {theirs}; family "
                f"{rule.family} needs a calibration mapping before these compare"
            )
        return False, f"{metric} does not compare across extractors ({mine} vs {theirs})"


class FingerprintBuilder:
    """Accumulates measurements with per-metric provenance."""

    def __init__(self, input_audio_hash: str, preprocessing_version: str) -> None:
        self._hash = input_audio_hash
        self._pre = preprocessing_version
        self._layers: dict[str, dict[str, Measurement]] = {
            "mix": {},
            "structure": {},
            "arrangement": {},
            "melody": {},
        }
        self._extractors: dict[str, str] = {}
        self._weights: dict[str, str] = {}

    def add(
        self,
        layer: str,
        measurements: dict[str, Measurement],
        extractor: str,
        weight_hash: str = "",
    ) -> FingerprintBuilder:
        if layer not in self._layers:
            raise KeyError(f"unknown layer {layer!r}")
        for metric in measurements:
            path = f"{layer}.{metric}"
            prior = self._extractors.get(path)
            if prior is not None and prior != extractor:
                raise ValueError(
                    f"{path} already recorded as produced by {prior}; a metric has "
                    f"exactly one extractor"
                )
            self._extractors[path] = extractor
            if weight_hash:
                self._weights[path] = weight_hash
        self._layers[layer].update(measurements)
        return self

    def build(self, config_hash: str = "") -> Fingerprint:
        return Fingerprint(
            provenance=FingerprintProvenance(
                input_audio_hash=self._hash,
                preprocessing_version=self._pre,
                metric_extractors=dict(self._extractors),
                metric_weight_hashes=dict(self._weights),
                extractor_config_hash=config_hash,
                computed_at=datetime.now(UTC).isoformat(),
            ),
            **{k: dict(v) for k, v in self._layers.items()},
        )
