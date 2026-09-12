"""P0-04: the Harness Compiler turns authoring state into an immutable snapshot.

The compiler consumes frozen contract records (``audio_harness.contracts``) and
emits a ``HarnessSnapshot`` through the frozen codec. Pipeline order mirrors
L2 section 11: schema validate -> resolve dependencies -> reject cycles ->
resolve references -> validate rules -> validate tool capability -> validate
provenance -> canonical serialize -> content hash -> immutable snapshot.

Determinism is a hard requirement: the same authoring content compiles to a
byte-identical snapshot payload and content hash. Authoring-only state
(``notes`` / ``review`` / ``confidence``), authoring list order and registry
dict order must never influence the result.
"""

from __future__ import annotations

import pytest
from audio_harness import compiler as hcomp
from audio_harness import contracts as hc

UTC_STAMP = "2026-09-11T12:00:00+00:00"
SNAPSHOT_ID = "snapshot.audio.delivery-basics-0.1.0"
COMPILER_VERSION = "audio-harness/0.1.0"

TOOL_CATALOG: dict[str, tuple[str, ...]] = {
    "true_peak_meter": ("true_peak_meter",),
    "loudness_meter": ("loudness_meter", "true_peak_meter"),
}


def a_rule(rule_id: str, condition: dict[str, object]) -> hc.Rule:
    return hc.Rule(
        rule_id=rule_id,
        name=rule_id.rsplit(".", 1)[-1],
        condition=condition,
        missing_input_policy=hc.MissingInputPolicy.FAIL,
        severity=hc.RuleSeverity.BLOCKING,
        created_at=UTC_STAMP,
    )


def a_package(package_id: str, depends_on: tuple[str, ...] = ()) -> hc.HarnessPackage:
    return hc.HarnessPackage(
        package_id=package_id,
        display_name=package_id,
        description=f"Authoring package {package_id}.",
        depends_on=depends_on,
        created_at=UTC_STAMP,
        updated_at=UTC_STAMP,
    )


def a_version(package_id: str, primitive_ids: tuple[str, ...]) -> hc.HarnessVersion:
    return hc.HarnessVersion(
        package_id=package_id,
        version="0.1.0",
        status=hc.LifecycleStatus.ACTIVE,
        execution_mode=hc.DEFAULT_EXECUTION_MODE,
        risk_level=hc.RiskLevel.MEDIUM,
        primitive_ids=primitive_ids,
        created_at=UTC_STAMP,
        created_by="author",
    )


def a_primitive(
    primitive_id: str,
    kind: hc.PrimitiveKind,
    authority: hc.Authority,
    risk: hc.RiskLevel,
    *,
    rule_ids: tuple[str, ...] = (),
    provenance_refs: tuple[hc.SourceRef, ...] = (),
    applicability: hc.Applicability | None = None,
) -> hc.HarnessPrimitive:
    return hc.HarnessPrimitive(
        primitive_id=primitive_id,
        kind=kind,
        name=primitive_id.rsplit(".", 1)[-1],
        authority=authority,
        risk_level=risk,
        status=hc.LifecycleStatus.ACTIVE,
        goal=f"Goal of {primitive_id}.",
        created_at=UTC_STAMP,
        updated_at=UTC_STAMP,
        rule_ids=rule_ids,
        provenance_refs=provenance_refs,
        applicability=applicability,
    )


def a_soft_primitive(primitive_id: str) -> hc.HarnessPrimitive:
    """A minimal soft (descriptive) authoring primitive for graph tests."""
    return a_primitive(
        primitive_id, hc.PrimitiveKind.EXAMPLE, hc.Authority.DESCRIPTIVE, hc.RiskLevel.LOW
    )


def authoring() -> dict[str, hcomp.PackageAuthoring]:
    """Two-package corpus: root `audio.delivery-basics` depends on
    `audio.qc-basics`. The root releases two executable primitives (each with a
    rule and provenance) plus one soft pattern, and requires two tools."""
    qc_entry = hcomp.PackageAuthoring(
        package=a_package("audio.qc-basics"),
        version=a_version("audio.qc-basics", ("audio.qc-basics.standard.true-peak",)),
        primitives=(
            a_primitive(
                "audio.qc-basics.standard.true-peak",
                hc.PrimitiveKind.STANDARD,
                hc.Authority.HARD,
                hc.RiskLevel.HIGH,
                rule_ids=("audio.qc-basics.rule.true-peak",),
                provenance_refs=(hc.SourceRef("standard:ebu-r128", hc.SourceKind.STANDARD),),
            ),
        ),
        rules=(
            a_rule(
                "audio.qc-basics.rule.true-peak",
                {"<": [{"var": "audio.true_peak_dbtp"}, -1.0]},
            ),
        ),
        required_tools=("true_peak_meter",),
    )

    lufs_rule = a_rule(
        "audio.delivery-basics.rule.lufs",
        {"<": [{"var": "audio.integrated_lufs"}, -14.0]},
    )
    limiter_rule = a_rule(
        "audio.delivery-basics.rule.limiter-headroom",
        {">": [{"var": "audio.limiter_headroom_db"}, -0.3]},
    )
    root_entry = hcomp.PackageAuthoring(
        package=a_package("audio.delivery-basics", ("audio.qc-basics",)),
        version=a_version(
            "audio.delivery-basics",
            (
                "audio.delivery-basics.pattern.chorus-energy",
                "audio.delivery-basics.standard.loudness",
                "audio.delivery-basics.technique.limiter",
            ),
        ),
        primitives=(
            a_primitive(
                "audio.delivery-basics.standard.loudness",
                hc.PrimitiveKind.STANDARD,
                hc.Authority.HARD,
                hc.RiskLevel.HIGH,
                rule_ids=("audio.delivery-basics.rule.lufs",),
                provenance_refs=(hc.SourceRef("standard:ebu-r128", hc.SourceKind.STANDARD),),
            ),
            a_primitive(
                "audio.delivery-basics.technique.limiter",
                hc.PrimitiveKind.TECHNIQUE,
                hc.Authority.CONDITIONAL,
                hc.RiskLevel.MEDIUM,
                rule_ids=("audio.delivery-basics.rule.limiter-headroom",),
                provenance_refs=(hc.SourceRef("textbook:mixing-ch7", hc.SourceKind.TEXTBOOK),),
                applicability=hc.Applicability(
                    task_kinds=("delivery",),
                    required_capabilities=("loudness_meter",),
                ),
            ),
            a_primitive(
                "audio.delivery-basics.pattern.chorus-energy",
                hc.PrimitiveKind.PATTERN,
                hc.Authority.CANDIDATE,
                hc.RiskLevel.LOW,
                applicability=hc.Applicability(task_kinds=("mixing",)),
            ),
            # Authored but NOT part of the released version: must not compile.
            a_primitive(
                "audio.delivery-basics.heuristic.draft-idea",
                hc.PrimitiveKind.HEURISTIC,
                hc.Authority.SUGGESTION,
                hc.RiskLevel.LOW,
            ),
        ),
        rules=(
            lufs_rule,
            limiter_rule,
            # Unreferenced by any released primitive: must not compile.
            a_rule(
                "audio.delivery-basics.rule.unbound",
                {"==": [{"var": "audio.format"}, "wav"]},
            ),
        ),
        required_tools=("loudness_meter", "true_peak_meter"),
    )
    return {"audio.qc-basics": qc_entry, "audio.delivery-basics": root_entry}


def compile_root(**overrides: object) -> hc.HarnessSnapshot:
    kwargs: dict[str, object] = {"snapshot_id": SNAPSHOT_ID, "compiled_at": UTC_STAMP}
    kwargs.update(overrides)
    return hcomp.compile_snapshot(
        authoring(),
        "audio.delivery-basics",
        **kwargs,  # type: ignore[arg-type]
    )


# --------------------------------------------------------------- happy path


def test_compiled_snapshot_is_verifiable_and_minimal() -> None:
    snapshot = compile_root(tool_catalog=TOOL_CATALOG)
    assert snapshot.snapshot_id == SNAPSHOT_ID
    assert snapshot.package_id == "audio.delivery-basics"
    assert snapshot.version_id == "audio.delivery-basics@0.1.0"
    assert snapshot.compiler_version == COMPILER_VERSION
    assert snapshot.verify_integrity()
    # primitives are sorted by id regardless of authoring order
    assert [p.primitive_id for p in snapshot.primitives] == [
        "audio.delivery-basics.pattern.chorus-energy",
        "audio.delivery-basics.standard.loudness",
        "audio.delivery-basics.technique.limiter",
    ]
    # only rules referenced by released primitives travel in the snapshot
    assert [r.rule_id for r in snapshot.rules] == [
        "audio.delivery-basics.rule.limiter-headroom",
        "audio.delivery-basics.rule.lufs",
    ]
    assert snapshot.required_tools == ("loudness_meter", "true_peak_meter")
    # provenance is aggregated, deduplicated and deterministic
    assert snapshot.provenance_refs == (
        hc.SourceRef("standard:ebu-r128", hc.SourceKind.STANDARD),
        hc.SourceRef("textbook:mixing-ch7", hc.SourceKind.TEXTBOOK),
    )


def test_snapshot_roundtrips_through_frozen_codec() -> None:
    snapshot = compile_root(tool_catalog=TOOL_CATALOG)
    payload = hc.to_payload(snapshot)
    rebuilt = hc.from_payload(hc.HarnessSnapshot, payload)
    assert rebuilt == snapshot
    assert rebuilt.verify_integrity()
    assert hc.canonical_json_bytes(hc.to_payload(rebuilt)) == hc.canonical_json_bytes(payload)


def test_authoring_state_never_reaches_the_snapshot_payload() -> None:
    snapshot = compile_root(tool_catalog=TOOL_CATALOG)
    flat = repr(hc.to_payload(snapshot))
    assert "notes" not in flat
    assert "review" not in flat
    assert "confidence" not in flat
    assert "status" not in flat.replace("lifecycle", "")  # resolved primitives have none


# ---------------------------------------------------------------- determinism


def test_same_content_compiles_to_byte_identical_snapshot() -> None:
    """Known-answer property: identical authoring content must produce an
    identical payload and hash -- across process runs, registry dict order,
    authoring list order, and regardless of authoring-only state."""
    first = compile_root(tool_catalog=TOOL_CATALOG)

    second_corpus = authoring()
    # same content, different registry insertion order
    reordered = {k: second_corpus[k] for k in reversed(list(second_corpus))}
    second = hcomp.compile_snapshot(
        reordered,
        "audio.delivery-basics",
        snapshot_id=SNAPSHOT_ID,
        compiled_at=UTC_STAMP,
        tool_catalog=dict(reversed(list(TOOL_CATALOG.items()))),
    )

    # same content with authoring-only state added and authoring order shuffled
    import dataclasses

    entry = second_corpus["audio.delivery-basics"]
    released = (
        "audio.delivery-basics.standard.loudness",
        "audio.delivery-basics.technique.limiter",
        "audio.delivery-basics.pattern.chorus-energy",
    )
    noisy_version = hc.HarnessVersion(
        package_id="audio.delivery-basics",
        version="0.1.0",
        status=hc.LifecycleStatus.ACTIVE,
        execution_mode=hc.DEFAULT_EXECUTION_MODE,
        risk_level=hc.RiskLevel.MEDIUM,
        primitive_ids=released,
        created_at=UTC_STAMP,
        created_by="author",
    )
    noisy_primitives = []
    for primitive in reversed(entry.primitives):
        if primitive.primitive_id == "audio.delivery-basics.standard.loudness":
            primitive = dataclasses.replace(
                primitive,
                notes="authoring note",
                confidence=0.87,
                review=hc.ReviewMetadata(
                    reviewer="engineer",
                    decision=hc.ReviewDecision.APPROVED,
                    reviewed_at=UTC_STAMP,
                ),
            )
        noisy_primitives.append(primitive)
    noisy_entry = hcomp.PackageAuthoring(
        package=entry.package,
        version=noisy_version,
        primitives=tuple(noisy_primitives),
        rules=tuple(reversed(entry.rules)),
        required_tools=("true_peak_meter", "loudness_meter"),
    )
    third = hcomp.compile_snapshot(
        {"audio.delivery-basics": noisy_entry, "audio.qc-basics": second_corpus["audio.qc-basics"]},
        "audio.delivery-basics",
        snapshot_id=SNAPSHOT_ID,
        compiled_at=UTC_STAMP,
        tool_catalog=TOOL_CATALOG,
    )

    assert hc.content_hash(hc.to_payload(first)) == hc.content_hash(hc.to_payload(second))
    assert hc.canonical_json_bytes(hc.to_payload(first)) == hc.canonical_json_bytes(
        hc.to_payload(second)
    )
    assert hc.content_hash(hc.to_payload(first)) == hc.content_hash(hc.to_payload(third))
    assert first == second == third


def test_known_answer_snapshot_hash() -> None:
    """Pinned known-answer: catches any drift in the compile pipeline."""
    snapshot = compile_root(tool_catalog=TOOL_CATALOG)
    assert snapshot.content_hash == (
        "901139f3eabc28710ac254902b0559b8f79e94ca4a73db3500abfeb08d3f8ca4"
    )


def test_different_content_yields_different_hash() -> None:
    base = compile_root(tool_catalog=TOOL_CATALOG)
    corpus = authoring()
    drifted = hcomp.compile_snapshot(
        corpus,
        "audio.delivery-basics",
        snapshot_id=SNAPSHOT_ID,
        compiled_at="2026-09-11T12:00:01+00:00",  # different stamp -> different snapshot
        tool_catalog=TOOL_CATALOG,
    )
    assert drifted.content_hash != base.content_hash
    assert drifted.snapshot_id == base.snapshot_id  # identity input, not derived


# ------------------------------------------------------ dependency resolution


def test_dependency_closure_is_deterministic_topological_order() -> None:
    corpus = {
        "a": hcomp.PackageAuthoring(
            package=a_package("a", ("b", "c")),
            version=a_version("a", ("a.p",)),
            primitives=(a_soft_primitive("a.p"),),
        ),
        "b": hcomp.PackageAuthoring(
            package=a_package("b", ("d",)),
            version=a_version("b", ("b.p",)),
            primitives=(a_soft_primitive("b.p"),),
        ),
        "c": hcomp.PackageAuthoring(
            package=a_package("c", ("d",)),
            version=a_version("c", ("c.p",)),
            primitives=(a_soft_primitive("c.p"),),
        ),
        "d": hcomp.PackageAuthoring(
            package=a_package("d"),
            version=a_version("d", ("d.p",)),
            primitives=(a_soft_primitive("d.p"),),
        ),
    }
    assert hcomp.dependency_closure(corpus, "a") == ("d", "b", "c", "a")


def test_diamond_dependency_compiles() -> None:
    corpus: dict[str, hcomp.PackageAuthoring] = {}
    for pid, deps in (("a", ("b", "c")), ("b", ("d",)), ("c", ("d",)), ("d", ())):
        corpus[pid] = hcomp.PackageAuthoring(
            package=a_package(pid, deps),
            version=a_version(pid, (f"{pid}.p",)),
            primitives=(a_soft_primitive(f"{pid}.p"),),
        )
    snapshot = hcomp.compile_snapshot(
        corpus, "a", snapshot_id="snapshot.a-0.1.0", compiled_at=UTC_STAMP
    )
    assert snapshot.verify_integrity()


def test_missing_dependency_is_rejected() -> None:
    corpus = {
        "audio.root": hcomp.PackageAuthoring(
            package=a_package("audio.root", ("audio.ghost",)),
            version=a_version("audio.root", ("audio.root.p",)),
            primitives=(a_soft_primitive("audio.root.p"),),
        )
    }
    with pytest.raises(hcomp.UnknownPackage, match="audio.ghost"):
        hcomp.compile_snapshot(
            corpus, "audio.root", snapshot_id="snapshot.audio.root-0.1.0", compiled_at=UTC_STAMP
        )


def test_dependency_cycle_is_rejected_with_path() -> None:
    corpus: dict[str, hcomp.PackageAuthoring] = {}
    for pid, deps in (("audio.x", ("audio.y",)), ("audio.y", ("audio.x",))):
        corpus[pid] = hcomp.PackageAuthoring(
            package=a_package(pid, deps),
            version=a_version(pid, (f"{pid}.p",)),
            primitives=(a_soft_primitive(f"{pid}.p"),),
        )
    with pytest.raises(hcomp.DependencyCycle, match="audio.x -> audio.y -> audio.x"):
        hcomp.compile_snapshot(
            corpus, "audio.x", snapshot_id="snapshot.audio.x-0.1.0", compiled_at=UTC_STAMP
        )


def test_unknown_root_package_is_rejected() -> None:
    with pytest.raises(hcomp.UnknownPackage, match="audio.absent"):
        hcomp.compile_snapshot(
            authoring(), "audio.absent", snapshot_id=SNAPSHOT_ID, compiled_at=UTC_STAMP
        )


def test_corpus_key_mismatch_is_rejected() -> None:
    corpus = authoring()
    corpus["wrong-key"] = corpus.pop("audio.qc-basics")
    with pytest.raises(hcomp.UnknownPackage, match="wrong-key"):
        hcomp.compile_snapshot(
            corpus, "audio.delivery-basics", snapshot_id=SNAPSHOT_ID, compiled_at=UTC_STAMP
        )


def swap_primitive(
    corpus: dict[str, hcomp.PackageAuthoring],
    primitive_id: str,
    replacement: hc.HarnessPrimitive,
) -> dict[str, hcomp.PackageAuthoring]:
    entry = corpus["audio.delivery-basics"]
    corpus["audio.delivery-basics"] = hcomp.PackageAuthoring(
        package=entry.package,
        version=entry.version,
        primitives=tuple(
            replacement if p.primitive_id == primitive_id else p for p in entry.primitives
        ),
        rules=entry.rules,
        required_tools=entry.required_tools,
    )
    return corpus


# ------------------------------------------------------ reference resolution


def test_unknown_primitive_reference_is_rejected() -> None:
    corpus = authoring()
    ghost = a_version(
        "audio.delivery-basics",
        ("audio.delivery-basics.standard.loudness", "audio.delivery-basics.standard.ghost"),
    )
    entry = corpus["audio.delivery-basics"]
    corpus["audio.delivery-basics"] = hcomp.PackageAuthoring(
        package=entry.package,
        version=ghost,
        primitives=entry.primitives,
        rules=entry.rules,
        required_tools=entry.required_tools,
    )
    with pytest.raises(hcomp.UnknownReference, match="audio.delivery-basics.standard.ghost"):
        hcomp.compile_snapshot(
            corpus, "audio.delivery-basics", snapshot_id=SNAPSHOT_ID, compiled_at=UTC_STAMP
        )


def test_unknown_rule_reference_is_rejected() -> None:
    corpus = authoring()
    unbound = a_primitive(
        "audio.delivery-basics.technique.limiter",
        hc.PrimitiveKind.TECHNIQUE,
        hc.Authority.CONDITIONAL,
        hc.RiskLevel.MEDIUM,
        rule_ids=("audio.delivery-basics.rule.ghost",),
        provenance_refs=(hc.SourceRef("textbook:mixing-ch7", hc.SourceKind.TEXTBOOK),),
    )
    with pytest.raises(hcomp.UnknownReference, match="audio.delivery-basics.rule.ghost"):
        hcomp.compile_snapshot(
            swap_primitive(corpus, "audio.delivery-basics.technique.limiter", unbound),
            "audio.delivery-basics",
            snapshot_id=SNAPSHOT_ID,
            compiled_at=UTC_STAMP,
        )


# ------------------------------------------------- authority/provenance rules


def test_conditional_authority_requires_a_bound_rule() -> None:
    corpus = authoring()
    ruleless = a_primitive(
        "audio.delivery-basics.technique.limiter",
        hc.PrimitiveKind.TECHNIQUE,
        hc.Authority.CONDITIONAL,
        hc.RiskLevel.MEDIUM,
        provenance_refs=(hc.SourceRef("textbook:mixing-ch7", hc.SourceKind.TEXTBOOK),),
    )
    with pytest.raises(hcomp.InvalidCompilation, match="conditional"):
        hcomp.compile_snapshot(
            swap_primitive(corpus, "audio.delivery-basics.technique.limiter", ruleless),
            "audio.delivery-basics",
            snapshot_id=SNAPSHOT_ID,
            compiled_at=UTC_STAMP,
        )


def test_executable_primitive_requires_provenance() -> None:
    corpus = authoring()
    unprovenanced = a_primitive(
        "audio.delivery-basics.standard.loudness",
        hc.PrimitiveKind.STANDARD,
        hc.Authority.HARD,
        hc.RiskLevel.HIGH,
        rule_ids=("audio.delivery-basics.rule.lufs",),
    )
    with pytest.raises(hcomp.InvalidCompilation, match="provenance"):
        hcomp.compile_snapshot(
            swap_primitive(corpus, "audio.delivery-basics.standard.loudness", unprovenanced),
            "audio.delivery-basics",
            snapshot_id=SNAPSHOT_ID,
            compiled_at=UTC_STAMP,
        )


def test_deprecated_version_still_compiles_for_replay() -> None:
    """A deprecated release stays compilable: history must stay reproducible."""
    corpus = authoring()
    entry = corpus["audio.delivery-basics"]
    deprecated = entry.version.transition(hc.LifecycleStatus.DEPRECATED, at=UTC_STAMP)
    corpus["audio.delivery-basics"] = hcomp.PackageAuthoring(
        package=entry.package,
        version=deprecated,
        primitives=entry.primitives,
        rules=entry.rules,
        required_tools=entry.required_tools,
    )
    snapshot = hcomp.compile_snapshot(
        corpus,
        "audio.delivery-basics",
        snapshot_id=SNAPSHOT_ID,
        compiled_at=UTC_STAMP,
        tool_catalog=TOOL_CATALOG,
    )
    assert snapshot.verify_integrity()


# ----------------------------------------------------- tool capability checks


def test_tool_catalog_is_required_when_tools_are_declared() -> None:
    with pytest.raises(hcomp.CapabilityViolation, match="tool catalog"):
        compile_root()


def test_unknown_required_tool_is_rejected() -> None:
    # true_peak_meter is required by the release but missing from the catalog
    with pytest.raises(hcomp.CapabilityViolation, match="true_peak_meter"):
        compile_root(tool_catalog={"loudness_meter": ("loudness_meter",)})


def test_uncovered_capability_is_rejected() -> None:
    # the limiter technique requires capability `loudness_meter`, which the
    # release's required tools do not provide under this catalog
    with pytest.raises(hcomp.CapabilityViolation, match="'loudness_meter'"):
        compile_root(
            tool_catalog={
                "true_peak_meter": ("true_peak_meter",),
                "loudness_meter": ("bass_management",),
            }
        )


def test_advisory_harness_needs_no_tool_catalog() -> None:
    """A pure advisory package with no tools and no capability requirements
    compiles without a tool catalog."""
    corpus = {
        "audio.notes": hcomp.PackageAuthoring(
            package=a_package("audio.notes"),
            version=a_version("audio.notes", ("audio.notes.example.aria",)),
            primitives=(
                a_primitive(
                    "audio.notes.example.aria",
                    hc.PrimitiveKind.EXAMPLE,
                    hc.Authority.DESCRIPTIVE,
                    hc.RiskLevel.LOW,
                ),
            ),
        )
    }
    snapshot = hcomp.compile_snapshot(
        corpus, "audio.notes", snapshot_id="snapshot.audio.notes-0.1.0", compiled_at=UTC_STAMP
    )
    assert snapshot.verify_integrity()
    assert snapshot.required_tools == ()


# ------------------------------------------------------------- error taxonomy


def test_compiler_errors_are_contract_validation_errors() -> None:
    for exc in (
        hcomp.CompilerError,
        hcomp.UnknownPackage,
        hcomp.DependencyCycle,
        hcomp.UnknownReference,
        hcomp.InvalidCompilation,
        hcomp.CapabilityViolation,
    ):
        assert issubclass(exc, hc.ContractValidationError)
        assert issubclass(exc, ValueError)
