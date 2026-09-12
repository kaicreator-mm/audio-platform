"""Phase-0 eval harness.

Platform level, because a second vertical reuses the skeleton.

Three false-green bugs were found here in successive reviews, all with the same
shape: **the gate checked less than the spec declared.**

  * round 1 -- raters were counted across the whole run, so 19 of 20 items could
    be unrated and still pass;
  * round 2 -- only the primary metric was evaluated, so an alignment run with
    10 ms boundary error, a 100% failure rate and 0% unit coverage passed, and a
    synthetic voice with every Burmese tone wrong passed on intelligibility
    alone;
  * round 3 -- scores were collapsed to a list per item, losing `rater_id`, so
    one person submitting three times counted as three raters.

Patching each in turn invites a fourth. The structural fix is that **each
MetricSpec carries its own requirement** and `evaluate()` iterates the spec, so
adding a metric adds it to the gate automatically. There is no longer anywhere
for a metric to hide.

One of these runs is the project's go/no-go, so a false pass here is the most
expensive bug in the codebase.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from media_core import Evidence, FrozenMapping, MissingEvidence, durable_reference, freeze
from media_core.canonical_data import content_hash

MANIFEST_SCHEMA = "apx.dataset-manifest/v1"
SPEC_SCHEMA = "apx.eval-spec/v2"
RUN_SCHEMA = "apx.eval-run/v3"
RESULT_SCHEMA = "apx.eval-gate-result/v3"


def _require_identifier(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError(f"{name} must be a non-empty string without leading/trailing whitespace")
    return value


def _require_optional_string(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _require_identifier(value, name)


def _require_finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


class MetricDirection(StrEnum):
    HIGHER_IS_BETTER = "higher_is_better"
    LOWER_IS_BETTER = "lower_is_better"


class MetricSource(StrEnum):
    OBJECTIVE = "objective"
    SUBJECTIVE = "subjective"


@dataclass(frozen=True, slots=True, init=False)
class EvalProtocol:
    """Pending or content-loaded collection instructions.

    The public constructor deliberately creates only a pending binding. The
    exchange loader owns strict JSON parsing and calls the private package
    factory below with the parsed content.
    """

    ref: str
    _content: FrozenMapping | None

    def __init__(self, ref: str) -> None:
        durable_reference(ref, "EvalProtocol.ref")
        object.__setattr__(self, "ref", ref)
        object.__setattr__(self, "_content", None)

    @property
    def content(self) -> FrozenMapping | None:
        return self._content

    @property
    def protocol_hash(self) -> str | None:
        return content_hash(self._content) if self._content is not None else None

    @property
    def ready(self) -> bool:
        return self._content is not None


def _loaded_eval_protocol(ref: str, content: Mapping[str, object]) -> EvalProtocol:
    """Package-private factory used only by :mod:`eval_harness.exchange`."""
    protocol = EvalProtocol(ref)
    frozen = freeze(content)
    if not isinstance(frozen, FrozenMapping):  # pragma: no cover - guarded by loader
        raise TypeError("loaded eval protocol content must be a mapping")
    object.__setattr__(protocol, "_content", frozen)
    return protocol


@dataclass(frozen=True, slots=True)
class MetricSpec:
    """A metric AND the conditions under which its value may be trusted.

    Coverage and rater requirements live here, not on the gate, so they cannot
    be forgotten when a metric is added.
    """

    name: str
    source: MetricSource
    direction: MetricDirection
    pass_threshold: float
    required: bool = True
    min_item_coverage: float = 1.0
    min_unique_raters_per_item: int = 0
    max_disagreement: float | None = None
    valid_min: float | None = None
    valid_max: float | None = None

    def __post_init__(self) -> None:
        _require_identifier(self.name, "MetricSpec.name")
        if not isinstance(self.source, MetricSource):
            raise ValueError(f"{self.name}: source must be a MetricSource")
        if not isinstance(self.direction, MetricDirection):
            raise ValueError(f"{self.name}: direction must be a MetricDirection")
        if type(self.required) is not bool:
            raise ValueError(f"{self.name}: required must be a boolean")
        object.__setattr__(
            self,
            "pass_threshold",
            _require_finite_number(self.pass_threshold, f"{self.name}.pass_threshold"),
        )
        object.__setattr__(
            self,
            "min_item_coverage",
            _require_finite_number(self.min_item_coverage, f"{self.name}.min_item_coverage"),
        )
        if isinstance(self.min_unique_raters_per_item, bool) or not isinstance(
            self.min_unique_raters_per_item, int
        ):
            raise ValueError(f"{self.name}: min_unique_raters_per_item must be an integer")
        for field_name in ("max_disagreement", "valid_min", "valid_max"):
            value = getattr(self, field_name)
            if value is not None:
                object.__setattr__(
                    self,
                    field_name,
                    _require_finite_number(value, f"{self.name}.{field_name}"),
                )
        if not 0 < self.min_item_coverage <= 1:
            raise ValueError(f"{self.name}: min_item_coverage must lie in (0, 1]")
        if self.min_unique_raters_per_item < 0:
            raise ValueError(f"{self.name}: min_unique_raters_per_item must be >= 0")
        if self.source is MetricSource.SUBJECTIVE and self.min_unique_raters_per_item < 1:
            raise ValueError(
                f"{self.name}: a subjective metric must require at least one rater per item"
            )
        if self.source is MetricSource.OBJECTIVE and self.min_unique_raters_per_item:
            raise ValueError(f"{self.name}: objective metrics do not have raters")
        if self.max_disagreement is not None and self.max_disagreement < 0:
            raise ValueError(f"{self.name}: max_disagreement must be finite and >= 0")
        if (
            self.valid_min is not None
            and self.valid_max is not None
            and self.valid_min > self.valid_max
        ):
            raise ValueError(f"{self.name}: valid_min must not exceed valid_max")
        if self.valid_min is not None and self.pass_threshold < self.valid_min:
            raise ValueError(f"{self.name}: pass_threshold is below the declared valid range")
        if self.valid_max is not None and self.pass_threshold > self.valid_max:
            raise ValueError(f"{self.name}: pass_threshold is above the declared valid range")

    def value_is_valid(self, value: float) -> bool:
        if not math.isfinite(value):
            return False
        if self.valid_min is not None and value < self.valid_min:
            return False
        if self.valid_max is not None and value > self.valid_max:
            return False
        return True

    def satisfied_by(self, value: float) -> bool:
        return (
            value >= self.pass_threshold
            if self.direction is MetricDirection.HIGHER_IS_BETTER
            else value <= self.pass_threshold
        )


@dataclass(frozen=True, slots=True)
class EvalGate:
    """Run-level conditions only. Per-metric conditions live on MetricSpec."""

    minimum_total_items: int
    ranking_metric: str = ""  # orders candidates; never decides pass/fail

    def __post_init__(self) -> None:
        if isinstance(self.minimum_total_items, bool) or not isinstance(
            self.minimum_total_items, int
        ):
            raise ValueError("minimum_total_items must be an integer")
        if self.minimum_total_items < 1:
            raise ValueError("minimum_total_items must be >= 1")
        if (
            not isinstance(self.ranking_metric, str)
            or self.ranking_metric.strip() != self.ranking_metric
        ):
            raise ValueError("ranking_metric must be a string without surrounding whitespace")


@dataclass(frozen=True, slots=True)
class EvalSpec:
    id: str
    dataset_manifest: str
    metrics: tuple[MetricSpec, ...]
    gate: EvalGate
    protocol: EvalProtocol
    dataset_split: str = "eval"

    def __post_init__(self) -> None:
        _require_identifier(self.id, "EvalSpec.id")
        durable_reference(self.dataset_manifest, "EvalSpec.dataset_manifest")
        if not isinstance(self.metrics, tuple) or not all(
            isinstance(metric, MetricSpec) for metric in self.metrics
        ):
            raise ValueError("EvalSpec.metrics must be a tuple of MetricSpec records")
        if not isinstance(self.gate, EvalGate):
            raise ValueError("EvalSpec.gate must be an EvalGate")
        if not isinstance(self.protocol, EvalProtocol):
            raise ValueError("EvalSpec.protocol must be an EvalProtocol")
        _require_identifier(self.dataset_split, "EvalSpec.dataset_split")
        names = [m.name for m in self.metrics]
        if not names:
            raise ValueError("EvalSpec must declare at least one metric")
        if len(names) != len(set(names)):
            raise ValueError(f"duplicate metric names in {self.id}: {names}")
        if self.gate.ranking_metric and self.gate.ranking_metric not in set(names):
            raise ValueError(
                f"ranking metric {self.gate.ranking_metric!r} is not declared by {self.id}"
            )

    def metric(self, name: str) -> MetricSpec | None:
        return next((m for m in self.metrics if m.name == name), None)

    @property
    def required_metrics(self) -> tuple[MetricSpec, ...]:
        return tuple(m for m in self.metrics if m.required)

    def canonical_payload(self) -> dict[str, object]:
        return {
            "schema": SPEC_SCHEMA,
            "id": self.id,
            "dataset_manifest": self.dataset_manifest,
            "dataset_split": self.dataset_split,
            "protocol": {
                "ref": self.protocol.ref,
                "protocol_hash": self.protocol.protocol_hash,
            },
            "metrics": [
                {
                    "name": metric.name,
                    "source": metric.source.value,
                    "direction": metric.direction.value,
                    "pass_threshold": metric.pass_threshold,
                    "required": metric.required,
                    "min_item_coverage": metric.min_item_coverage,
                    "min_unique_raters_per_item": metric.min_unique_raters_per_item,
                    "max_disagreement": metric.max_disagreement,
                    "valid_min": metric.valid_min,
                    "valid_max": metric.valid_max,
                }
                for metric in self.metrics
            ],
            "gate": {
                "minimum_total_items": self.gate.minimum_total_items,
                "ranking_metric": self.gate.ranking_metric,
            },
        }

    @property
    def spec_hash(self) -> str:
        return content_hash(self.canonical_payload())


@dataclass(frozen=True, slots=True)
class ManifestEntry:
    """Audio may live outside git; the dataset's IDENTITY may not."""

    item_id: str
    audio_hash: str
    storage_ref: str
    annotation_hash: str | None = None
    annotator_set: str | None = None
    split: str = "eval"
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    licence: str | None = None

    def __post_init__(self) -> None:
        _require_identifier(self.item_id, "ManifestEntry.item_id")
        _require_identifier(self.audio_hash, "ManifestEntry.audio_hash")
        durable_reference(self.storage_ref, "ManifestEntry.storage_ref")
        _require_optional_string(self.annotation_hash, "ManifestEntry.annotation_hash")
        _require_optional_string(self.annotator_set, "ManifestEntry.annotator_set")
        _require_identifier(self.split, "ManifestEntry.split")
        _require_identifier(self.created_at, "ManifestEntry.created_at")
        _require_optional_string(self.licence, "ManifestEntry.licence")


@dataclass(frozen=True, slots=True)
class DatasetManifest:
    name: str
    version: str
    entries: tuple[ManifestEntry, ...]

    def __post_init__(self) -> None:
        _require_identifier(self.name, "DatasetManifest.name")
        _require_identifier(self.version, "DatasetManifest.version")
        if not isinstance(self.entries, tuple) or not all(
            isinstance(entry, ManifestEntry) for entry in self.entries
        ):
            raise ValueError("DatasetManifest.entries must be a tuple of ManifestEntry records")
        ids = [e.item_id for e in self.entries]
        if len(ids) != len(set(ids)):
            dup = sorted(k for k, n in Counter(ids).items() if n > 1)
            raise ValueError(f"duplicate item_id(s) in dataset manifest: {dup[:5]}")
        for e in self.entries:
            if not e.item_id or not e.audio_hash or not e.storage_ref:
                raise ValueError("manifest entries require item_id, audio_hash and storage_ref")

    @property
    def item_ids(self) -> frozenset[str]:
        return frozenset(e.item_id for e in self.entries)

    @property
    def dataset_hash(self) -> str:
        return content_hash(
            {
                "schema": MANIFEST_SCHEMA,
                "name": self.name,
                "version": self.version,
                "items": [
                    {
                        "item_id": e.item_id,
                        "audio_hash": e.audio_hash,
                        "storage_ref": e.storage_ref,
                        "annotation_hash": e.annotation_hash,
                        "annotator_set": e.annotator_set,
                        "split": e.split,
                        "licence": e.licence,
                    }
                    for e in sorted(self.entries, key=lambda x: x.item_id)
                ],
            }
        )


@dataclass(frozen=True, slots=True)
class Rating:
    item_id: str
    rater_id: str
    metric: str
    score: float
    comment: str | None = None
    rated_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def __post_init__(self) -> None:
        _require_identifier(self.item_id, "Rating.item_id")
        _require_identifier(self.rater_id, "Rating.rater_id")
        _require_identifier(self.metric, "Rating.metric")
        object.__setattr__(self, "score", _require_finite_number(self.score, "Rating.score"))
        if self.comment is not None and not isinstance(self.comment, str):
            raise ValueError("Rating.comment must be a string or null")
        _require_identifier(self.rated_at, "Rating.rated_at")


@dataclass(frozen=True, slots=True)
class ObjectiveMeasure:
    item_id: str
    metric: str
    value: float

    def __post_init__(self) -> None:
        _require_identifier(self.item_id, "ObjectiveMeasure.item_id")
        _require_identifier(self.metric, "ObjectiveMeasure.metric")
        object.__setattr__(
            self, "value", _require_finite_number(self.value, "ObjectiveMeasure.value")
        )


def _rating_sort_key(rating: Rating) -> tuple[str, str, str, float, bool, str, str]:
    """Total order, including fields beyond the invalid logical duplicate key."""
    return (
        rating.metric,
        rating.item_id,
        rating.rater_id,
        rating.score,
        rating.comment is None,
        rating.comment or "",
        rating.rated_at,
    )


def _objective_sort_key(measure: ObjectiveMeasure) -> tuple[str, str, float]:
    return (measure.metric, measure.item_id, measure.value)


@dataclass(frozen=True, slots=True)
class MetricResult:
    metric: str
    value: float | None
    item_coverage: float
    min_observations: int
    disagreement: float | None
    passed: bool
    failures: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class PendingItem:
    """One manifest item that has fewer observations than its requirement."""

    item_id: str
    observed: int
    required: int


@dataclass(frozen=True, slots=True)
class MetricCoverage:
    """A deterministic coverage snapshot for one declared metric."""

    metric: str
    total_items: int
    observed_items: int
    qualified_items: int
    observed_item_coverage: float
    item_coverage: float
    required_observations_per_item: int
    minimum_observations: int
    pending_items: tuple[PendingItem, ...] = field(default_factory=tuple)

    @property
    def complete(self) -> bool:
        return not self.pending_items

    @property
    def qualified_item_coverage(self) -> float:
        return self.item_coverage


@dataclass(frozen=True, slots=True)
class CoverageReport:
    """Coverage for every metric in an :class:`EvalRun` snapshot."""

    spec_id: str
    spec_hash: str
    candidate: str
    dataset_hash: str
    metrics: tuple[MetricCoverage, ...]

    def metric(self, name: str) -> MetricCoverage | None:
        return next((metric for metric in self.metrics if metric.metric == name), None)


@dataclass(frozen=True, slots=True)
class GateResult:
    spec_id: str
    spec_hash: str
    candidate: str
    passed: bool
    metric_results: tuple[MetricResult, ...]
    failures: tuple[str, ...] = field(default_factory=tuple)
    ranking_metric: str = ""
    ranking_value: float | None = None

    def summary(self) -> str:
        if self.passed:
            vals = ", ".join(f"{m.metric}={m.value}" for m in self.metric_results)
            return f"PASS {self.candidate}: {vals}"
        return f"FAIL {self.candidate}: " + "; ".join(self.failures)

    def canonical_payload(self) -> dict[str, object]:
        return {"schema": RESULT_SCHEMA, **asdict(self)}

    @property
    def result_hash(self) -> str:
        return content_hash(self.canonical_payload())


@dataclass(frozen=True, slots=True)
class EvalRun:
    spec: EvalSpec
    candidate: str
    manifest: DatasetManifest
    run_id: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    ratings: tuple[Rating, ...] = field(default_factory=tuple)
    objective: tuple[ObjectiveMeasure, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.spec, EvalSpec):
            raise ValueError("EvalRun.spec must be an EvalSpec")
        if not isinstance(self.manifest, DatasetManifest):
            raise ValueError("EvalRun.manifest must be a DatasetManifest")
        _require_identifier(self.candidate, "EvalRun.candidate")
        _require_identifier(self.run_id, "EvalRun.run_id")
        ratings = tuple(self.ratings)
        objective = tuple(self.objective)
        if not all(isinstance(rating, Rating) for rating in ratings):
            raise ValueError("EvalRun.ratings must contain Rating records")
        if not all(isinstance(measure, ObjectiveMeasure) for measure in objective):
            raise ValueError("EvalRun.objective must contain ObjectiveMeasure records")
        object.__setattr__(self, "ratings", ratings)
        object.__setattr__(self, "objective", objective)
        unexpected_splits = sorted(
            {
                entry.split
                for entry in self.manifest.entries
                if entry.split != self.spec.dataset_split
            }
        )
        if unexpected_splits:
            raise ValueError(
                f"manifest contains split(s) {unexpected_splits!r}; "
                f"EvalSpec requires only {self.spec.dataset_split!r}"
            )

    def canonical_payload(self) -> dict[str, object]:
        return {
            "schema": RUN_SCHEMA,
            "spec_id": self.spec.id,
            "spec_hash": self.spec.spec_hash,
            "candidate": self.candidate,
            "run_id": self.run_id,
            "dataset_hash": self.manifest.dataset_hash,
            "ratings": [asdict(r) for r in sorted(self.ratings, key=_rating_sort_key)],
            "objective": [asdict(o) for o in sorted(self.objective, key=_objective_sort_key)],
        }

    @property
    def run_hash(self) -> str:
        return content_hash(self.canonical_payload())

    def _metric_coverage(self, spec: MetricSpec) -> MetricCoverage:
        total = len(self.manifest.entries)
        required = spec.min_unique_raters_per_item if spec.source is MetricSource.SUBJECTIVE else 1
        covered = self._covered(spec)
        counts = [covered.get(item_id, 0) for item_id in sorted(self.manifest.item_ids)]
        observed_items = sum(count > 0 for count in counts)
        qualified_items = sum(count >= required for count in counts)
        pending = tuple(
            PendingItem(item_id=item_id, observed=covered.get(item_id, 0), required=required)
            for item_id in sorted(self.manifest.item_ids)
            if covered.get(item_id, 0) < required
        )
        return MetricCoverage(
            metric=spec.name,
            total_items=total,
            observed_items=observed_items,
            qualified_items=qualified_items,
            observed_item_coverage=observed_items / total if total else 0.0,
            item_coverage=qualified_items / total if total else 0.0,
            required_observations_per_item=required,
            minimum_observations=min(counts, default=0),
            pending_items=pending,
        )

    def coverage(self) -> CoverageReport:
        """Return immutable, recomputable coverage without persisting aggregates."""
        return CoverageReport(
            spec_id=self.spec.id,
            spec_hash=self.spec.spec_hash,
            candidate=self.candidate,
            dataset_hash=self.manifest.dataset_hash,
            metrics=tuple(self._metric_coverage(spec) for spec in self.spec.metrics),
        )

    def _ratings_by_item(self, metric: str) -> dict[str, dict[str, float]]:
        """item -> rater -> score.

        Keyed by rater. Collapsing to a list is what let one person submitting
        three times look like a panel of three.
        """
        out: dict[str, dict[str, float]] = {}
        for r in sorted(self.ratings, key=_rating_sort_key):
            if r.metric == metric:
                out.setdefault(r.item_id, {})[r.rater_id] = r.score
        return out

    def _objective_by_item(self, metric: str) -> dict[str, list[float]]:
        out: dict[str, list[float]] = {}
        for o in sorted(self.objective, key=_objective_sort_key):
            if o.metric == metric:
                out.setdefault(o.item_id, []).append(o.value)
        return out

    def _covered(self, spec: MetricSpec) -> dict[str, int]:
        if spec.source is MetricSource.SUBJECTIVE:
            return {i: len(v) for i, v in self._ratings_by_item(spec.name).items()}
        return {i: len(v) for i, v in self._objective_by_item(spec.name).items()}

    def _qualified_item_ids(self, spec: MetricSpec) -> tuple[str, ...]:
        coverage = self._metric_coverage(spec)
        pending = {item.item_id for item in coverage.pending_items}
        return tuple(
            item_id for item_id in sorted(self.manifest.item_ids) if item_id not in pending
        )

    def integrity_failures(self) -> list[str]:
        known = self.manifest.item_ids
        problems: list[str] = []
        if not self.spec.protocol.ready:
            problems.append(
                f"evaluation protocol {self.spec.protocol.ref!r} has no loaded reviewed content"
            )
        declared = {metric.name: metric for metric in self.spec.metrics}

        ghosts = sorted(
            ({r.item_id for r in self.ratings} | {o.item_id for o in self.objective}) - known
        )
        if ghosts:
            problems.append(f"observations for item(s) not in the manifest: {ghosts[:5]}")

        unknown_r = sorted({r.metric for r in self.ratings if r.metric not in declared})
        if unknown_r:
            problems.append(f"ratings use undeclared metric(s): {unknown_r[:5]}")
        wrong_r = sorted(
            {
                r.metric
                for r in self.ratings
                if r.metric in declared and declared[r.metric].source is not MetricSource.SUBJECTIVE
            }
        )
        if wrong_r:
            problems.append(f"ratings supplied for objective metric(s): {wrong_r[:5]}")

        unknown_o = sorted({o.metric for o in self.objective if o.metric not in declared})
        if unknown_o:
            problems.append(f"objective measures use undeclared metric(s): {unknown_o[:5]}")
        wrong_o = sorted(
            {
                o.metric
                for o in self.objective
                if o.metric in declared and declared[o.metric].source is not MetricSource.OBJECTIVE
            }
        )
        if wrong_o:
            problems.append(f"objective measures supplied for subjective metric(s): {wrong_o[:5]}")

        dup_r = sorted(
            k
            for k, n in Counter((r.item_id, r.rater_id, r.metric) for r in self.ratings).items()
            if n > 1
        )
        if dup_r:
            problems.append(
                f"{len(dup_r)} duplicate (item, rater, metric) rating(s), e.g. {dup_r[:2]}"
            )

        dup_o = sorted(
            k for k, n in Counter((o.item_id, o.metric) for o in self.objective).items() if n > 1
        )
        if dup_o:
            problems.append(
                f"{len(dup_o)} duplicate (item, metric) objective measure(s) with no "
                f"declared aggregation, e.g. {dup_o[:2]}"
            )
        return problems

    def value(self, metric: str) -> float | None:
        """Item-balanced aggregate.

        A clip with 30 raters must not outweigh nine clips with three raters each;
        otherwise adding extra reviewers only to flattering items can push a gate
        over its threshold without changing the dataset. First aggregate within
        each item, then give every manifest item equal weight.
        """
        spec = self.spec.metric(metric)
        if spec is None:
            return None
        qualified = self._qualified_item_ids(spec)
        if spec.source is MetricSource.SUBJECTIVE:
            ratings = self._ratings_by_item(metric)
            per_item = [
                statistics.fmean(
                    ratings[item_id][rater_id] for rater_id in sorted(ratings[item_id])
                )
                for item_id in qualified
            ]
        else:
            objective = self._objective_by_item(metric)
            per_item = [statistics.fmean(objective[item_id]) for item_id in qualified]
        return statistics.fmean(per_item) if per_item else None

    def disagreement(self, metric: str) -> float | None:
        """Mean per-item spread. High means the RUBRIC is unclear."""
        spec = self.spec.metric(metric)
        if spec is None or spec.source is not MetricSource.SUBJECTIVE:
            return None
        ratings = self._ratings_by_item(metric)
        spreads = [
            statistics.pstdev(ratings[item_id][rater_id] for rater_id in sorted(ratings[item_id]))
            for item_id in self._qualified_item_ids(spec)
            if len(ratings[item_id]) > 1
        ]
        return statistics.fmean(spreads) if spreads else None

    def evaluate_metric(self, spec: MetricSpec) -> MetricResult:
        metric_coverage = self._metric_coverage(spec)
        coverage = metric_coverage.item_coverage
        spread = self.disagreement(spec.name)
        value = self.value(spec.name)
        failures: list[str] = []

        if spec.source is MetricSource.SUBJECTIVE:
            observed_values = [
                score
                for per_rater in self._ratings_by_item(spec.name).values()
                for score in per_rater.values()
            ]
        else:
            observed_values = [
                score
                for per_item in self._objective_by_item(spec.name).values()
                for score in per_item
            ]
        invalid_values = sorted(v for v in observed_values if not spec.value_is_valid(v))
        if invalid_values:
            failures.append(
                f"{spec.name}: {len(invalid_values)} observation(s) outside the declared "
                f"valid range or non-finite, e.g. {invalid_values[:3]}"
            )

        if coverage < spec.min_item_coverage:
            failures.append(
                f"{spec.name}: item coverage {coverage:.0%} below required "
                f"{spec.min_item_coverage:.0%}"
            )
            if spec.min_unique_raters_per_item:
                thin = [item.item_id for item in metric_coverage.pending_items]
                failures.append(
                    f"{spec.name}: {len(thin)} item(s) below "
                    f"{spec.min_unique_raters_per_item} unique rater(s), e.g. {thin[:3]}"
                )
        if (
            spec.max_disagreement is not None
            and spread is not None
            and spread > spec.max_disagreement
        ):
            failures.append(
                f"{spec.name}: disagreement {spread:.2f} exceeds "
                f"{spec.max_disagreement:.2f}; clarify the rubric"
            )
        if value is None:
            failures.append(f"{spec.name}: no value recorded")
        elif not spec.satisfied_by(value):
            failures.append(
                f"{spec.name}={value:.3f} fails threshold {spec.pass_threshold} "
                f"({spec.direction.value})"
            )

        return MetricResult(
            metric=spec.name,
            value=value,
            item_coverage=coverage,
            min_observations=metric_coverage.minimum_observations,
            disagreement=spread,
            passed=not failures,
            failures=tuple(failures),
        )

    def evaluate(self) -> GateResult:
        failures = self.integrity_failures()
        if len(self.manifest.entries) < self.spec.gate.minimum_total_items:
            failures.append(
                f"dataset has {len(self.manifest.entries)} items, gate requires "
                f"{self.spec.gate.minimum_total_items}"
            )

        results = tuple(self.evaluate_metric(m) for m in self.spec.metrics)
        for r, m in zip(results, self.spec.metrics, strict=True):
            if m.required and not r.passed:
                failures.extend(r.failures)

        ranking = self.spec.gate.ranking_metric
        return GateResult(
            spec_id=self.spec.id,
            spec_hash=self.spec.spec_hash,
            candidate=self.candidate,
            passed=not failures,
            metric_results=results,
            failures=tuple(failures),
            ranking_metric=ranking,
            ranking_value=self.value(ranking) if ranking else None,
        )

    def as_evidence(self, run_ref: str) -> Evidence:
        """Create Evidence only from this run's raw observations and a pass."""
        result = self.evaluate()
        if not result.passed:
            raise MissingEvidence(
                f"cannot create Evidence from failed run {self.run_id} for {self.spec.id}"
            )
        return Evidence.build(
            spec_id=self.spec.id,
            spec_hash=self.spec.spec_hash,
            run_id=self.run_id,
            candidate=self.candidate,
            dataset_hash=self.manifest.dataset_hash,
            results=result.canonical_payload(),
            passed=True,
            run_ref=run_ref,
            run_payload=self.canonical_payload(),
        )


def rank(runs: list[EvalRun]) -> list[GateResult]:
    """Order candidates by the ranking metric on the SAME experiment.

    Ranking decides ORDER only; every required metric decides pass/fail. Runs
    from different specs or dataset identities are not candidates in one race.
    """
    if not runs:
        return []
    first = runs[0]
    for run in runs[1:]:
        if run.spec.id != first.spec.id:
            raise ValueError("cannot rank runs from different EvalSpec ids")
        if run.spec.spec_hash != first.spec.spec_hash:
            raise ValueError("cannot rank runs from different EvalSpec definitions")
        if run.manifest.dataset_hash != first.manifest.dataset_hash:
            raise ValueError("cannot rank candidates evaluated on different dataset identities")
    results = [r.evaluate() for r in runs]
    spec = first.spec.metric(results[0].ranking_metric)
    higher = spec is None or spec.direction is MetricDirection.HIGHER_IS_BETTER
    return sorted(
        results,
        key=lambda g: (
            g.ranking_value is None,
            -(g.ranking_value or 0) if higher else (g.ranking_value or 0),
            g.candidate,
        ),
    )
