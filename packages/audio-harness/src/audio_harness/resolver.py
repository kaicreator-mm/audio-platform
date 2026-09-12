"""The progressive Harness Resolver: filter deterministically, then select
from a bounded candidate set (P0-04; L2 section 12).

Two stages, in this order:

**Stage 1 -- deterministic applicability filter.** Facets come from the frozen
``Applicability`` record plus the primitive's risk level. An empty facet means
"no constraint from this facet"; a non-empty facet must be satisfiable:

* ``task_kinds`` -- context ``task_kind`` must be one of them (empty matches
  any task kind);
* ``scopes`` / ``asset_types`` -- at least one token must overlap the context;
* ``required_capabilities`` -- all tokens must be available in the context;
* ``preconditions`` -- all tokens must be satisfied in the context;
* risk level -- if the context sets ``max_risk``, primitives riskier than the
  cap are excluded (low < medium < high).

**Stage 2 -- optional AI-assisted selection behind an explicit port.** The
``SelectionPort`` receives ONLY the bounded ``CandidateSet`` produced by
stage 1 -- structurally it cannot see the whole snapshot corpus, so an LLM can
never freely pick from the entire Harness. The port is invoked only when
deterministic filtering leaves MORE THAN ONE equally valid candidate; with zero
or one survivor the resolver short-circuits deterministically. The default
``DeterministicSelector`` needs no AI at all: it picks the lexicographically
first candidate, so plain resolution is fully deterministic.

Determinism contract: same snapshot + same context + same selector behaviour
=> same result, independent of the snapshot's internal primitive order.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .contracts.records import Applicability, HarnessSnapshot, ResolvedPrimitive
from .contracts.vocabularies import RiskLevel

#: Default maximum number of candidates a selector may be offered.
DEFAULT_CANDIDATE_BOUND = 32

_RISK_ORDER: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
}


class ResolverError(ValueError):
    """The resolution context violates the resolver's input contract."""


@dataclass(frozen=True)
class ResolutionContext:
    """The deterministic operation context stage 1 filters against.

    All facets are optional; an entirely empty context only constrains risk
    (never, unless ``max_risk`` is set) and matches every applicability.
    """

    task_kind: str | None = None
    scopes: tuple[str, ...] = ()
    asset_types: tuple[str, ...] = ()
    available_capabilities: tuple[str, ...] = ()
    satisfied_preconditions: tuple[str, ...] = ()
    max_risk: RiskLevel | None = None
    candidate_bound: int = DEFAULT_CANDIDATE_BOUND

    def __post_init__(self) -> None:
        if self.task_kind is not None and (
            not isinstance(self.task_kind, str) or not self.task_kind
        ):
            raise ResolverError("task_kind must be None or a non-empty string")
        for facet in (
            self.scopes,
            self.asset_types,
            self.available_capabilities,
            self.satisfied_preconditions,
        ):
            if not isinstance(facet, tuple) or not all(isinstance(v, str) for v in facet):
                raise ResolverError("context facets must be tuples of strings")
        if self.max_risk is not None:
            try:
                object.__setattr__(self, "max_risk", RiskLevel(self.max_risk))
            except ValueError:
                raise ResolverError(
                    f"max_risk must be a RiskLevel, got {self.max_risk!r}"
                ) from None
        if isinstance(self.candidate_bound, bool) or not isinstance(self.candidate_bound, int):
            raise ResolverError(
                f"candidate_bound must be an integer >= 1, got {self.candidate_bound!r}"
            )
        if self.candidate_bound < 1:
            raise ResolverError(
                f"candidate_bound must be an integer >= 1, got {self.candidate_bound!r}"
            )


@dataclass(frozen=True)
class CandidateSet:
    """The bounded output of stage 1: at most ``bound`` primitives, sorted by
    id, plus the true match count so truncation is visible, never silent."""

    primitives: tuple[ResolvedPrimitive, ...]
    total_matched: int
    bound: int

    @property
    def truncated(self) -> bool:
        return self.total_matched > self.bound


class SelectionPort(Protocol):
    """The injectable stage-2 selection port.

    An AI Runtime adapter (P0-08 integration, not this package) implements
    this to make the final pick. By construction an implementation only ever
    observes the bounded candidate set -- never the snapshot, registry or
    corpus -- so AI selection cannot exceed the deterministic filter's result.
    """

    def select(self, candidates: CandidateSet, context: ResolutionContext) -> ResolvedPrimitive: ...


class DeterministicSelector:
    """The default stage-2 selector: content-agnostic, picks the
    lexicographically first candidate. Needs no AI and never varies."""

    def select(self, candidates: CandidateSet, context: ResolutionContext) -> ResolvedPrimitive:
        return candidates.primitives[0]


@dataclass(frozen=True)
class ResolutionResult:
    """Outcome of resolving one snapshot against one context."""

    selected: ResolvedPrimitive | None
    candidates: CandidateSet
    ai_assisted: bool = False


def filter_primitives(snapshot: HarnessSnapshot, context: ResolutionContext) -> CandidateSet:
    """Stage 1: deterministic applicability filtering with a bounded result."""
    matched = sorted(
        (p for p in snapshot.primitives if _applies(p, context)),
        key=lambda p: p.primitive_id,
    )
    return CandidateSet(
        primitives=tuple(matched[: context.candidate_bound]),
        total_matched=len(matched),
        bound=context.candidate_bound,
    )


def resolve_primitives(
    snapshot: HarnessSnapshot,
    context: ResolutionContext,
    *,
    selector: SelectionPort | None = None,
) -> ResolutionResult:
    """Resolve the context-relevant primitive of a pinned snapshot.

    With zero or one surviving candidate the outcome is deterministic and no
    selector runs. With several candidates the injected ``selector`` decides;
    without one the deterministic default applies and ``ai_assisted`` stays
    False.
    """
    candidates = filter_primitives(snapshot, context)
    if candidates.total_matched == 0:
        return ResolutionResult(selected=None, candidates=candidates)
    if candidates.total_matched == 1:
        return ResolutionResult(
            selected=candidates.primitives[0],
            candidates=candidates,
        )
    if selector is None:
        return ResolutionResult(
            selected=DeterministicSelector().select(candidates, context),
            candidates=candidates,
        )
    return ResolutionResult(
        selected=selector.select(candidates, context),
        candidates=candidates,
        ai_assisted=True,
    )


def _applies(primitive: ResolvedPrimitive, context: ResolutionContext) -> bool:
    facets = primitive.applicability
    if facets is None:
        facets = _EMPTY_FACETS
    if facets.task_kinds:
        if context.task_kind is None or context.task_kind not in facets.task_kinds:
            return False
    if facets.scopes and not _overlaps(facets.scopes, context.scopes):
        return False
    if facets.asset_types and not _overlaps(facets.asset_types, context.asset_types):
        return False
    if facets.required_capabilities and not set(facets.required_capabilities) <= set(
        context.available_capabilities
    ):
        return False
    if facets.preconditions and not set(facets.preconditions) <= set(
        context.satisfied_preconditions
    ):
        return False
    if context.max_risk is not None and (
        _RISK_ORDER[primitive.risk_level] > _RISK_ORDER[context.max_risk]
    ):
        return False
    return True


def _overlaps(facet: tuple[str, ...], context_values: tuple[str, ...]) -> bool:
    return not set(facet).isdisjoint(context_values)


_EMPTY_FACETS = Applicability()
