"""P0-06: deterministic evaluator for the frozen typed Rule AST.

Semantics frozen by these tests (contracts are P0-02's; the evaluator must
implement them without coercion, without I/O and fail-closed):

* strict JSON kinds -- bool is NOT a number, ``"1" != 1``, int/float are one
  ``number`` kind; ordering across kinds is an ERROR, equality across kinds is
  simply false (Cedar/CEL-style heterogeneous equality);
* missing inputs follow the rule's ``MissingInputPolicy`` and can never yield
  PASS; ``exists`` is the only presence probe and never triggers a policy;
* depth/node budgets are enforced AT EVALUATION time on the raw AST, so a
  condition that bypasses validation still cannot hang or crash the walker;
* every evaluation returns a deterministic reason trace (same inputs ->
  identical result object, including dict ordering in the context).
"""

from __future__ import annotations

import ast
import builtins
from pathlib import Path

import pytest
from audio_harness import contracts as hc
from audio_harness import rules_eval

UTC_STAMP = "2026-09-11T12:00:00+00:00"

RULES_EVAL_SOURCE = Path(hc.__file__).parent.parent / "rules_eval.py"


def a_rule(
    condition: object, policy: hc.MissingInputPolicy = hc.MissingInputPolicy.UNKNOWN
) -> hc.Rule:
    return hc.Rule(
        rule_id="audio.delivery.rule.true-peak-ceiling",
        name="True peak ceiling",
        condition=condition,  # type: ignore[arg-type]
        missing_input_policy=policy,
        severity=hc.RuleSeverity.BLOCKING,
        created_at=UTC_STAMP,
    )


TRUE_PEAK_CONDITION: object = {
    "all": [
        {"var": "measurements.true_peak_dbtp"},
        {"<=": [{"var": "measurements.true_peak_dbtp"}, -1.0]},
    ]
}


# ------------------------------------------------------------ operator matrix


@pytest.mark.parametrize(
    ("condition", "inputs", "expected"),
    [
        # all / any / not
        ({"all": [{"==": [1, 1]}, {"<": [1, 2]}]}, {}, "pass"),
        ({"all": [{"==": [1, 1]}, {"==": [1, 2]}]}, {}, "fail"),
        ({"any": [{"==": [1, 2]}, {">": [2, 1]}]}, {}, "pass"),
        ({"any": [{"==": [1, 2]}, {"==": [2, 3]}]}, {}, "fail"),
        ({"not": [{"==": [1, 2]}]}, {}, "pass"),
        ({"not": [{"==": [1, 1]}]}, {}, "fail"),
        ({"not": [{"not": [{"==": [1, 1]}]}]}, {}, "pass"),
        # exists: presence probe, missing -> false, never UNKNOWN
        ({"exists": [{"var": "a.b"}]}, {"a": {"b": 0}}, "pass"),
        ({"exists": [{"var": "a.b"}]}, {"a": {}}, "fail"),
        ({"not": [{"exists": [{"var": "a.b"}]}]}, {}, "pass"),
        ({"exists": [{"var": "a.b"}]}, {"a": {"b": None}}, "pass"),  # explicit null exists
        # in: membership via strict equality, kind mismatches simply do not match
        ({"in": [{"var": "codec"}, ["wav", "flac"]]}, {"codec": "flac"}, "pass"),
        ({"in": [{"var": "codec"}, ["wav", "flac"]]}, {"codec": "mp3"}, "fail"),
        ({"in": [1, [True, "1", 1]]}, {}, "pass"),  # no bool/str coercion, matches 1
        ({"in": [True, [1]]}, {}, "fail"),
        ({"in": [{"var": "n"}, {"var": "allowed"}]}, {"n": 2, "allowed": [1, 2]}, "pass"),
        # equality / inequality: int and float are one number kind
        ({"==": [1, 1.0]}, {}, "pass"),
        ({"==": ["1", 1]}, {}, "fail"),
        ({"==": [True, 1]}, {}, "fail"),
        ({"==": [True, True]}, {}, "pass"),
        ({"==": [None, None]}, {}, "pass"),
        ({"==": [[1, "a"], [1, "a"]]}, {}, "pass"),
        ({"==": [[1, 2], [1, 2, 3]]}, {}, "fail"),
        (
            {"==": [{"var": "a"}, {"var": "b"}]},
            {"a": {"x": [True, 1]}, "b": {"x": [True, 1]}},
            "pass",
        ),
        (
            {"==": [{"var": "a"}, {"var": "b"}]},
            {"a": {"x": [True, 1]}, "b": {"x": [True, 2]}},
            "fail",
        ),
        ({"!=": ["1", 1]}, {}, "pass"),
        ({"!=": [1, 1]}, {}, "fail"),
        # ordering: numbers and strings, never bool/null/lists
        ({">": [2, 1.5]}, {}, "pass"),
        ({"<=": [-1.0, -1.0]}, {}, "pass"),
        ({">=": [{"var": "m"}, -14.0]}, {"m": -14.0}, "pass"),
        ({"<": ["flac", "wav"]}, {}, "pass"),  # deterministic codepoint order
        ({">": ["a", "b"]}, {}, "fail"),
        # boolean leaves
        ({"all": [True, {"==": [1, 1]}]}, {}, "pass"),
        ({"any": [False, {"==": [1, 2]}]}, {}, "fail"),
    ],
)
def test_operator_matrix(condition: object, inputs: dict[str, object], expected: str) -> None:
    result = rules_eval.evaluate_condition(condition, inputs)
    assert result.outcome is rules_eval.RuleEvaluationOutcome(expected)
    assert result.passed is (expected == "pass")
    assert result.trace  # every evaluation carries a reason trace


def test_true_peak_rule_passes_and_fails_against_measurements() -> None:
    rule = a_rule(TRUE_PEAK_CONDITION)
    ok = rules_eval.evaluate_rule(rule, {"measurements": {"true_peak_dbtp": -2.5}})
    assert ok.outcome is rules_eval.RuleEvaluationOutcome.PASS
    hot = rules_eval.evaluate_rule(rule, {"measurements": {"true_peak_dbtp": 0.0}})
    assert hot.outcome is rules_eval.RuleEvaluationOutcome.FAIL


# --------------------------------------------------------------- type mismatch


@pytest.mark.parametrize(
    ("condition", "inputs"),
    [
        ({">": ["a", 1]}, {}),  # string vs number
        ({">": [True, False]}, {}),  # bools are not orderable
        ({"<": [None, 1]}, {}),  # null is not orderable
        ({">=": [[1], [2]]}, {}),  # arrays are not orderable
        ({"<": [{"<": [1, 2]}, True]}, {}),  # bool operand ordering
        # no substring trick against a string haystack: fail closed
        ({"in": [{"var": "tags"}, {"var": "blob"}]}, {"tags": "wav", "blob": "wav;flac"}),
        ({"all": ["yes"]}, {}),  # non-bool literal where a condition is required
        ({"any": [3.5]}, {}),  # numbers are not truthy either
    ],
)
def test_type_mismatches_are_fail_closed_errors(
    condition: object, inputs: dict[str, object]
) -> None:
    result = rules_eval.evaluate_condition(condition, inputs)
    assert result.outcome is rules_eval.RuleEvaluationOutcome.ERROR
    assert any(entry.status == "error" for entry in result.trace)


def test_bare_var_condition_is_a_presence_assertion() -> None:
    """A bare var asserts presence; its value is never truthed."""
    for value in (True, False, 0, "", None):
        result = rules_eval.evaluate_condition({"var": "x"}, {"x": value})
        assert result.outcome is rules_eval.RuleEvaluationOutcome.PASS, value
    missing = rules_eval.evaluate_condition({"var": "x"}, {})
    assert missing.outcome is rules_eval.RuleEvaluationOutcome.UNKNOWN
    # value decisions are explicit comparisons
    flag = rules_eval.evaluate_condition({"==": [{"var": "ready"}, True]}, {"ready": False})
    assert flag.outcome is rules_eval.RuleEvaluationOutcome.FAIL


def test_comparison_of_mismatched_kinds_never_errors_for_equality() -> None:
    """Cedar/CEL semantics: == across kinds is false, ordering across kinds errors."""
    eq = rules_eval.evaluate_condition({"==": [{"var": "x"}, 1]}, {"x": "1"})
    assert eq.outcome is rules_eval.RuleEvaluationOutcome.FAIL
    ordering = rules_eval.evaluate_condition({">": [{"var": "x"}, 0]}, {"x": "1"})
    assert ordering.outcome is rules_eval.RuleEvaluationOutcome.ERROR


# --------------------------------------------------- missing inputs and policy


@pytest.mark.parametrize(
    ("policy", "expected"),
    [
        (hc.MissingInputPolicy.UNKNOWN, "unknown"),
        (hc.MissingInputPolicy.NOT_APPLICABLE, "not_applicable"),
        (hc.MissingInputPolicy.FAIL, "fail"),
    ],
)
def test_missing_measurement_follows_the_policy_never_pass(
    policy: hc.MissingInputPolicy, expected: str
) -> None:
    rule = a_rule(TRUE_PEAK_CONDITION, policy=policy)
    result = rules_eval.evaluate_rule(rule, {"measurements": {}})
    assert result.outcome is rules_eval.RuleEvaluationOutcome(expected)
    assert result.passed is False
    assert result.missing_policy_applied is True
    assert "measurements.true_peak_dbtp" in result.summary


def test_policy_is_not_applied_when_outcome_is_determinate() -> None:
    """False dominates all: a missing sibling must not flip FAIL to UNKNOWN."""
    rule = a_rule(
        {"all": [{"==": [1, 2]}, {">": [{"var": "missing.value"}, 0]}]},
        policy=hc.MissingInputPolicy.UNKNOWN,
    )
    result = rules_eval.evaluate_rule(rule, {})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.FAIL
    assert result.missing_policy_applied is False


def test_true_dominates_any_over_a_missing_sibling() -> None:
    rule = a_rule(
        {"any": [{"==": [1, 1]}, {">": [{"var": "missing.value"}, 0]}]},
        policy=hc.MissingInputPolicy.FAIL,
    )
    result = rules_eval.evaluate_rule(rule, {})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.PASS


def test_unknown_propagates_through_not_and_any() -> None:
    condition: object = {"not": [{"any": [{"==": [1, 2]}, {"var": "flag"}]}]}
    result = rules_eval.evaluate_condition(condition, {})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.UNKNOWN


def test_missing_haystack_var_is_unknown() -> None:
    condition: object = {"in": ["wav", {"var": "accepted"}]}
    assert (
        rules_eval.evaluate_condition(condition, {}).outcome
        is rules_eval.RuleEvaluationOutcome.UNKNOWN
    )


def test_exists_never_triggers_the_missing_input_policy() -> None:
    rule = a_rule(
        {"not": [{"exists": [{"var": "flags.bypass"}]}]},
        policy=hc.MissingInputPolicy.FAIL,
    )
    result = rules_eval.evaluate_rule(rule, {})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.PASS
    assert result.missing_policy_applied is False


def test_present_but_null_value_compares_by_kind() -> None:
    assert (
        rules_eval.evaluate_condition({"==": [{"var": "x"}, None]}, {"x": None}).outcome
        is rules_eval.RuleEvaluationOutcome.PASS
    )
    assert (
        rules_eval.evaluate_condition({">": [{"var": "x"}, 0]}, {"x": None}).outcome
        is rules_eval.RuleEvaluationOutcome.ERROR
    )


def test_unresolvable_path_through_a_non_mapping_is_fail_closed() -> None:
    result = rules_eval.evaluate_condition({"var": "measurements.peak"}, {"measurements": "oops"})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.ERROR


def test_evaluation_context_path_resolution() -> None:
    ctx = rules_eval.EvaluationContext({"a": {"b": {"c": 7}}})
    hit = ctx.resolve("a.b.c")
    assert hit.present is True and hit.value == 7
    miss = ctx.resolve("a.b.x")
    assert miss.present is False and miss.error is None
    deep_miss = ctx.resolve("a.x.c")
    assert deep_miss.present is False
    broken = ctx.resolve("a.b.c.d")
    assert broken.present is False and broken.error is not None


# ---------------------------------------------------------- budgets at runtime


def not_chain(depth: int) -> object:
    node: object = {"var": "x"}
    for _ in range(depth):
        node = {"not": [node]}
    return node


def test_depth_budget_is_enforced_at_evaluation_time() -> None:
    inside = rules_eval.evaluate_condition(not_chain(hc.MAX_AST_DEPTH - 1), {"x": True})
    assert inside.outcome is not rules_eval.RuleEvaluationOutcome.ERROR  # at the limit is fine
    beyond = rules_eval.evaluate_condition(not_chain(hc.MAX_AST_DEPTH), {"x": True})
    assert beyond.outcome is rules_eval.RuleEvaluationOutcome.ERROR
    assert any("MAX_AST_DEPTH" in entry.detail for entry in beyond.trace)


def test_node_budget_is_enforced_at_evaluation_time() -> None:
    wide: object = {"all": [{"==": [1, 1]} for _ in range(hc.MAX_AST_NODES + 10)]}
    result = rules_eval.evaluate_condition(wide, {})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.ERROR
    assert any("MAX_AST_NODES" in entry.detail for entry in result.trace)


def test_adversarial_ast_never_hangs_or_crashes() -> None:
    """A condition that bypassed validate_rule_condition must still be stopped."""
    deep = rules_eval.evaluate_condition(not_chain(5_000), {"x": True})
    assert deep.outcome is rules_eval.RuleEvaluationOutcome.ERROR
    huge: object = {"all": [True] * 500_000}
    assert rules_eval.evaluate_condition(huge, {}).outcome is rules_eval.RuleEvaluationOutcome.ERROR
    nested: object = {"all": [[[[1]]]]}
    assert (
        rules_eval.evaluate_condition(nested, {}).outcome is rules_eval.RuleEvaluationOutcome.ERROR
    )


@pytest.mark.parametrize(
    "condition",
    [
        {"regex": ["loudness", ".*"]},  # unknown operator
        {"not": [{"==": [1, 1]}, {"==": [2, 2]}]},  # wrong arity
        {">": [{"var": "x"}]},  # wrong arity
        {"all": []},  # empty conjunction
        {"var": ["loudness", -14.0]},  # inline default (forbidden shape)
        {"var": 3},  # non-string path
        {"var": "Loudness.LUFS"},  # bad path
        {"in": [{"var": "x"}, 3]},  # scalar haystack
        {"in": [{"var": "x"}]},  # wrong arity
        {"in": []},  # wrong arity
        {"all": [{"in": [{"var": "x"}, [1, {"a": 1}]]}]},  # non-scalar list item
        {"==": [1, 2], "<": [2, 1]},  # multi-key node
        {},  # empty node
        [[1], [2]],  # list literal as condition
        5,  # not a node at all
        None,
    ],
)
def test_structural_violations_are_controlled_error_results(condition: object) -> None:
    result = rules_eval.evaluate_condition(condition, {"x": 1})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.ERROR
    assert result.trace
    assert result.passed is False


def test_valid_ast_never_errors_in_the_walker() -> None:
    """Budget arithmetic of the walker mirrors validate_rule_condition exactly."""
    hc.validate_rule_condition(not_chain(hc.MAX_AST_DEPTH - 1))
    hc.validate_rule_condition(TRUE_PEAK_CONDITION)
    for condition in (not_chain(hc.MAX_AST_DEPTH - 1), TRUE_PEAK_CONDITION):
        inputs = {"measurements": {"true_peak_dbtp": -2.0}, "x": True}
        result = rules_eval.evaluate_condition(condition, inputs)
        assert result.outcome is not rules_eval.RuleEvaluationOutcome.ERROR


# ------------------------------------------------------------------ determinism


def test_same_input_yields_identical_result_and_trace() -> None:
    rule = a_rule(TRUE_PEAK_CONDITION, policy=hc.MissingInputPolicy.FAIL)
    inputs = {"measurements": {"true_peak_dbtp": -2.0}, "flags": {"bypass": False}}
    runs = [rules_eval.evaluate_rule(rule, inputs) for _ in range(5)]
    first = runs[0]
    assert all(run == first and run.trace == first.trace for run in runs)


def test_context_dict_ordering_cannot_change_the_result() -> None:
    rule = a_rule(
        {
            "all": [
                {"<=": [{"var": "m.peak"}, -1.0]},
                {"in": [{"var": "m.codec"}, ["wav", "flac"]]},
                {"==": [{"var": "m.meta"}, {"var": "m.other"}]},
            ]
        }
    )
    ctx_a = {
        "m": {"peak": -2.0, "codec": "wav", "meta": {"a": 1, "b": 2}, "other": {"a": 1, "b": 2}}
    }
    ctx_b = {
        "m": {"other": {"b": 2, "a": 1}, "codec": "wav", "meta": {"b": 2, "a": 1}, "peak": -2.0}
    }
    assert rules_eval.evaluate_rule(rule, ctx_a) == rules_eval.evaluate_rule(rule, ctx_b)


def test_unknown_summary_lists_missing_paths_deterministically() -> None:
    rule = a_rule(
        {"all": [{">": [{"var": "b.two"}, 0]}, {">": [{"var": "a.one"}, 0]}]},
        policy=hc.MissingInputPolicy.UNKNOWN,
    )
    result = rules_eval.evaluate_rule(rule, {})
    assert result.outcome is rules_eval.RuleEvaluationOutcome.UNKNOWN
    assert result.summary == (
        "missing input(s) b.two, a.one mapped to 'unknown' by policy 'unknown'"
    )


# ----------------------------------------------------------------- reason trace


def test_trace_names_rule_path_and_comparison() -> None:
    rule = a_rule(TRUE_PEAK_CONDITION)
    result = rules_eval.evaluate_rule(rule, {"measurements": {"true_peak_dbtp": 0.0}})
    assert result.rule_id == rule.rule_id
    assert result.rule_id is not None
    assert any(
        entry.node_path == "$.all[1].<=[0]" and entry.status == "value" for entry in result.trace
    )
    comparison = [e for e in result.trace if e.node_path == "$.all[1]" and e.operator == "<="]
    assert comparison == [
        rules_eval.RuleTraceEntry(
            node_path="$.all[1]",
            operator="<=",
            status="false",
            detail="<=(0.0, -1.0) -> false",
        )
    ]


def test_trace_of_missing_var_is_explicit() -> None:
    rule = a_rule(TRUE_PEAK_CONDITION)
    result = rules_eval.evaluate_rule(rule, {"measurements": {}})
    assert any(
        entry.operator == "var"
        and entry.status == "unknown"
        and "measurements.true_peak_dbtp" in entry.detail
        for entry in result.trace
    )


# -------------------------------------------------------------- API boundaries


def test_evaluate_rule_rejects_non_rule_and_non_mapping() -> None:
    rule = a_rule(TRUE_PEAK_CONDITION)
    with pytest.raises(TypeError):
        rules_eval.evaluate_rule("true-peak", {"measurements": {}})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        rules_eval.evaluate_rule(rule, "measurements")  # type: ignore[arg-type]


def test_non_canonical_inputs_are_rejected_at_the_boundary() -> None:
    rule = a_rule(TRUE_PEAK_CONDITION)
    with pytest.raises(hc.CanonicalizationError):
        rules_eval.evaluate_rule(rule, {"measurements": {"peak": {1, 2}}})  # type: ignore[arg-type]
    with pytest.raises(hc.CanonicalizationError):
        rules_eval.evaluate_rule(rule, {"measurements": {"peak": float("nan")}})


def test_bare_condition_result_has_no_rule_identity_or_policy() -> None:
    result = rules_eval.evaluate_condition({"==": [1, 1]}, {})
    assert result.rule_id is None
    assert result.missing_policy is None
    assert result.missing_policy_applied is False
    assert result.passed is True


def test_evaluate_rule_echoes_the_policy() -> None:
    rule = a_rule(TRUE_PEAK_CONDITION, policy=hc.MissingInputPolicy.NOT_APPLICABLE)
    result = rules_eval.evaluate_rule(rule, {})
    assert result.missing_policy is hc.MissingInputPolicy.NOT_APPLICABLE


# -------------------------------------------------------------- I/O impossible


_ALLOWED_IMPORT_ROOTS = {
    "__future__",
    "dataclasses",
    "enum",
    "json",
    "collections",
    "audio_harness",
}
_FORBIDDEN_CALLS = {
    "eval",
    "exec",
    "compile",
    "open",
    "__import__",
    "globals",
    "locals",
    "vars",
    "breakpoint",
    "input",
    "getattr",
    "setattr",
    "delattr",
}
_FORBIDDEN_NAMES = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "pathlib",
    "requests",
    "urllib",
    "http",
    "importlib",
    "builtins",
}


def test_evaluator_module_is_pure_computation() -> None:
    tree = ast.parse(RULES_EVAL_SOURCE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                assert root in _ALLOWED_IMPORT_ROOTS, (
                    f"forbidden import in rules_eval.py: {alias.name}"
                )
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                assert node.module in {"contracts", "contracts.common"}, (
                    f"unexpected relative import: {node.module}"
                )
            else:
                root = (node.module or "").split(".")[0]
                assert root in _ALLOWED_IMPORT_ROOTS, (
                    f"forbidden import in rules_eval.py: {node.module}"
                )
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in _FORBIDDEN_CALLS, f"forbidden call: {node.func.id}"
        if isinstance(node, ast.Name):
            assert node.id not in _FORBIDDEN_NAMES, f"forbidden name: {node.id}"


def test_evaluation_performs_no_io_even_with_hostile_builtins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """eval/exec and sockets are refused at runtime; the static scan above
    additionally forbids compile/open/__import__/imports in the module source."""

    def _boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("the evaluator attempted I/O or dynamic code execution")

    for name in ("eval", "exec"):
        monkeypatch.setattr(builtins, name, _boom)
    import socket

    monkeypatch.setattr(socket, "socket", _boom)

    rule = a_rule(TRUE_PEAK_CONDITION, policy=hc.MissingInputPolicy.FAIL)
    missing = rules_eval.evaluate_rule(rule, {})
    assert missing.outcome is rules_eval.RuleEvaluationOutcome.FAIL
    present = rules_eval.evaluate_rule(rule, {"measurements": {"true_peak_dbtp": -3.0}})
    assert present.outcome is rules_eval.RuleEvaluationOutcome.PASS
