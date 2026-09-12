"""P0-04: the progressive Resolver loads harness context deterministically.

Stage 1 is a deterministic applicability filter over the frozen facets
(``Applicability`` + risk level). Stage 2 is an optional AI-assisted selection
behind an injectable port: the port receives ONLY the bounded, filtered
candidate set -- never the whole snapshot corpus -- and is invoked only when
deterministic filtering leaves more than one equally valid candidate.
"""

from __future__ import annotations

import pytest
from audio_harness import contracts as hc
from audio_harness import resolver as hres

UTC_STAMP = "2026-09-11T12:00:00+00:00"


def a_snapshot(
    primitives: tuple[hc.ResolvedPrimitive, ...],
    rules: tuple[hc.Rule, ...] = (),
) -> hc.HarnessSnapshot:
    return hc.HarnessSnapshot(
        snapshot_id="snapshot.mix-0.1.0",
        package_id="mix",
        version_id="mix@0.1.0",
        compiler_version="audio-harness/0.1.0",
        compiled_at=UTC_STAMP,
        primitives=primitives,
        rules=rules,
        required_tools=(),
    )


def a_resolved(
    primitive_id: str,
    kind: hc.PrimitiveKind,
    authority: hc.Authority,
    risk: hc.RiskLevel = hc.RiskLevel.LOW,
    *,
    applicability: hc.Applicability | None = None,
    rule_ids: tuple[str, ...] = (),
) -> hc.ResolvedPrimitive:
    return hc.ResolvedPrimitive(
        primitive_id=primitive_id,
        kind=kind,
        name=primitive_id.rsplit(".", 1)[-1],
        authority=authority,
        risk_level=risk,
        goal=f"Goal of {primitive_id}.",
        applicability=applicability,
        rule_ids=rule_ids,
    )


CORPUS = a_snapshot(
    (
        a_resolved(
            "mix.convention.genre-balance",
            hc.PrimitiveKind.CONVENTION,
            hc.Authority.CONTEXT,
        ),
        a_resolved(
            "mix.heuristic.vocal-reverb",
            hc.PrimitiveKind.HEURISTIC,
            hc.Authority.SUGGESTION,
            applicability=hc.Applicability(task_kinds=("mastering",)),
        ),
        a_resolved(
            "mix.pattern.chorus-energy",
            hc.PrimitiveKind.PATTERN,
            hc.Authority.CANDIDATE,
            applicability=hc.Applicability(task_kinds=("mixing",), scopes=("pop",)),
        ),
        a_resolved(
            "mix.technique.mid-side",
            hc.PrimitiveKind.TECHNIQUE,
            hc.Authority.SUGGESTION,
            applicability=hc.Applicability(preconditions=("session.grouped",)),
        ),
        a_resolved(
            "mix.technique.parallel-compression",
            hc.PrimitiveKind.TECHNIQUE,
            hc.Authority.SUGGESTION,
            applicability=hc.Applicability(
                task_kinds=("mixing",),
                scopes=("pop", "rock"),
                required_capabilities=("sidechain",),
            ),
        ),
        a_resolved(
            "mix.standard.true-peak",
            hc.PrimitiveKind.STANDARD,
            hc.Authority.HARD,
            hc.RiskLevel.HIGH,
            applicability=hc.Applicability(asset_types=("wav",)),
            rule_ids=("mix.rule.true-peak",),
        ),
    ),
    rules=(
        hc.Rule(
            rule_id="mix.rule.true-peak",
            name="true-peak",
            condition={"<": [{"var": "audio.true_peak_dbtp"}, -1.0]},
            missing_input_policy=hc.MissingInputPolicy.FAIL,
            severity=hc.RuleSeverity.BLOCKING,
            created_at=UTC_STAMP,
        ),
    ),
)


def a_mixing_context(**overrides: object) -> hres.ResolutionContext:
    fields: dict[str, object] = {
        "task_kind": "mixing",
        "scopes": ("pop",),
        "asset_types": ("wav",),
        "available_capabilities": ("sidechain",),
        "satisfied_preconditions": ("session.grouped",),
    }
    fields.update(overrides)
    return hres.ResolutionContext(**fields)  # type: ignore[arg-type]


class SpySelector:
    """Records what a stage-2 selector is allowed to see."""

    def __init__(self) -> None:
        self.calls: list[tuple[hres.CandidateSet, hres.ResolutionContext]] = []

    def select(
        self, candidates: hres.CandidateSet, context: hres.ResolutionContext
    ) -> hc.ResolvedPrimitive:
        self.calls.append((candidates, context))
        return candidates.primitives[-1]


# ---------------------------------------------------- stage 1: filter facets


def test_irrelevant_primitives_are_filtered_out() -> None:
    candidates = hres.filter_primitives(CORPUS, a_mixing_context())
    ids = [p.primitive_id for p in candidates.primitives]
    assert ids == [
        "mix.convention.genre-balance",
        "mix.pattern.chorus-energy",
        "mix.standard.true-peak",
        "mix.technique.mid-side",
        "mix.technique.parallel-compression",
    ]
    assert "mix.heuristic.vocal-reverb" not in ids  # task kind mastering
    assert candidates.total_matched == 5
    assert not candidates.truncated


def test_empty_applicability_matches_any_context() -> None:
    candidates = hres.filter_primitives(CORPUS, a_mixing_context(scopes=(), asset_types=()))
    assert "mix.convention.genre-balance" in [p.primitive_id for p in candidates.primitives]


def test_scope_and_asset_type_facets_require_overlap() -> None:
    pop_only = hres.filter_primitives(CORPUS, a_mixing_context(scopes=("jazz",)))
    assert "mix.pattern.chorus-energy" not in [p.primitive_id for p in pop_only.primitives]

    no_assets = hres.filter_primitives(CORPUS, a_mixing_context(asset_types=()))
    assert "mix.standard.true-peak" not in [p.primitive_id for p in no_assets.primitives]


def test_task_kind_facet_with_unknown_context_kind_excludes_primitive() -> None:
    candidates = hres.filter_primitives(CORPUS, a_mixing_context(task_kind="mastering"))
    ids = [p.primitive_id for p in candidates.primitives]
    assert "mix.pattern.chorus-energy" not in ids
    assert "mix.heuristic.vocal-reverb" in ids


def test_required_capabilities_and_preconditions_must_be_satisfied() -> None:
    poor = hres.filter_primitives(
        CORPUS,
        a_mixing_context(available_capabilities=(), satisfied_preconditions=()),
    )
    ids = [p.primitive_id for p in poor.primitives]
    assert "mix.technique.parallel-compression" not in ids
    assert "mix.technique.mid-side" not in ids
    assert "mix.convention.genre-balance" in ids


def test_risk_cap_excludes_riskier_primitives() -> None:
    capped = hres.filter_primitives(CORPUS, a_mixing_context(max_risk=hc.RiskLevel.MEDIUM))
    assert "mix.standard.true-peak" not in [p.primitive_id for p in capped.primitives]
    uncapped = hres.filter_primitives(CORPUS, a_mixing_context())
    assert "mix.standard.true-peak" in [p.primitive_id for p in uncapped.primitives]


def test_candidate_set_is_bounded_and_reports_truncation() -> None:
    candidates = hres.filter_primitives(CORPUS, a_mixing_context(candidate_bound=2))
    assert len(candidates.primitives) == 2
    assert candidates.total_matched == 5
    assert candidates.bound == 2
    assert candidates.truncated
    # deterministic top-K: the lexicographically first matched candidates
    assert [p.primitive_id for p in candidates.primitives] == [
        "mix.convention.genre-balance",
        "mix.pattern.chorus-energy",
    ]


def test_filtering_is_deterministic_regardless_of_snapshot_order() -> None:
    shuffled = a_snapshot(tuple(reversed(CORPUS.primitives)))
    first = hres.filter_primitives(CORPUS, a_mixing_context())
    second = hres.filter_primitives(shuffled, a_mixing_context())
    assert first == second


# ------------------------------------------- stage 2: bounded candidate pick


def test_default_selection_is_deterministic() -> None:
    result = hres.resolve_primitives(CORPUS, a_mixing_context())
    assert result.selected is not None
    assert result.selected.primitive_id == "mix.convention.genre-balance"
    assert result.ai_assisted is False


def test_selector_receives_only_the_bounded_candidate_set() -> None:
    spy = SpySelector()
    result = hres.resolve_primitives(
        CORPUS, a_mixing_context(candidate_bound=2, max_risk=hc.RiskLevel.MEDIUM), selector=spy
    )
    assert len(spy.calls) == 1
    seen, context = spy.calls[0]
    # the port never sees the whole corpus -- only the bounded candidates
    assert [p.primitive_id for p in seen.primitives] == [
        "mix.convention.genre-balance",
        "mix.pattern.chorus-energy",
    ]
    assert seen.total_matched == 4  # risk cap removed the hard standard
    assert context.max_risk is hc.RiskLevel.MEDIUM
    assert result.selected is not None
    assert result.selected.primitive_id == "mix.pattern.chorus-energy"  # spy picks last
    assert result.ai_assisted is True


def test_selector_is_not_invoked_for_a_single_candidate() -> None:
    spy = SpySelector()
    solo = a_snapshot(
        (
            a_resolved(
                "mix.heuristic.vocal-reverb",
                hc.PrimitiveKind.HEURISTIC,
                hc.Authority.SUGGESTION,
                applicability=hc.Applicability(task_kinds=("mastering",)),
            ),
            a_resolved(
                "mix.pattern.drone-bed",
                hc.PrimitiveKind.PATTERN,
                hc.Authority.CANDIDATE,
                applicability=hc.Applicability(
                    task_kinds=("mastering",), preconditions=("session.mastered",)
                ),
            ),
        )
    )
    result = hres.resolve_primitives(solo, a_mixing_context(task_kind="mastering"), selector=spy)
    assert spy.calls == []  # one deterministic survivor: AI selection unnecessary
    assert result.selected is not None
    assert result.selected.primitive_id == "mix.heuristic.vocal-reverb"
    assert result.ai_assisted is False


def test_no_candidates_resolves_to_none_without_selector_call() -> None:
    spy = SpySelector()
    narrow = a_snapshot(
        (
            a_resolved(
                "mix.heuristic.vocal-reverb",
                hc.PrimitiveKind.HEURISTIC,
                hc.Authority.SUGGESTION,
                applicability=hc.Applicability(task_kinds=("mastering",)),
            ),
        )
    )
    result = hres.resolve_primitives(narrow, a_mixing_context(task_kind="mixing"), selector=spy)
    assert result.selected is None
    assert result.candidates.total_matched == 0
    assert result.ai_assisted is False
    assert spy.calls == []


def test_resolution_is_deterministic() -> None:
    first = hres.resolve_primitives(CORPUS, a_mixing_context(), selector=SpySelector())
    second = hres.resolve_primitives(CORPUS, a_mixing_context(), selector=SpySelector())
    assert first == second


# --------------------------------------------------------------- validation


def test_invalid_candidate_bound_is_rejected() -> None:
    with pytest.raises(hres.ResolverError, match="candidate_bound"):
        a_mixing_context(candidate_bound=0)


def test_max_risk_accepts_the_frozen_vocabulary_only() -> None:
    assert a_mixing_context(max_risk="high").max_risk is hc.RiskLevel.HIGH  # type: ignore[arg-type]
    with pytest.raises(hres.ResolverError, match="max_risk"):
        a_mixing_context(max_risk="spicy")  # type: ignore[arg-type]


def test_candidate_set_is_never_larger_than_the_bound() -> None:
    for bound in (1, 3, 32):
        candidates = hres.filter_primitives(CORPUS, a_mixing_context(candidate_bound=bound))
        assert len(candidates.primitives) <= bound
