"""P0-02 contract freeze: typed JSON Rule AST + Rule record.

The evaluator (P0-06) will implement exactly the operator vocabulary, arities
and budgets frozen here. A rule is DATA: no eval/exec, no dynamic operators,
no inline defaults that could turn missing data into a PASS. Changing any
assertion in this file is a contract version bump (ADR-0033).
"""

from __future__ import annotations

import dataclasses

import pytest
from audio_harness import contracts as hc

UTC_STAMP = "2026-09-11T12:00:00+00:00"


def a_rule(**overrides: object) -> hc.Rule:
    fields: dict[str, object] = {
        "rule_id": "audio.delivery.rule.true-peak-ceiling",
        "name": "True peak ceiling",
        "condition": {
            "all": [
                {"var": "measurements.true_peak_dbtp"},
                {"<=": [{"var": "measurements.true_peak_dbtp"}, -1.0]},
            ]
        },
        "missing_input_policy": hc.MissingInputPolicy.UNKNOWN,
        "severity": hc.RuleSeverity.BLOCKING,
        "created_at": UTC_STAMP,
    }
    fields.update(overrides)
    return hc.Rule(**fields)  # type: ignore[arg-type]


# ------------------------------------------------------------- vocabulary


def test_operator_vocabulary_is_frozen() -> None:
    assert {op.value for op in hc.RuleOperator} == {
        "all",
        "any",
        "not",
        "exists",
        "in",
        "==",
        "!=",
        ">",
        ">=",
        "<",
        "<=",
    }


def test_missing_input_policy_can_never_gain_pass() -> None:
    """Missing measurement must NOT default to PASS -- the only allowed
    missing-data outcomes are explicit UNKNOWN / NOT_APPLICABLE / FAIL."""
    assert {p.value for p in hc.MissingInputPolicy} == {
        "unknown",
        "not_applicable",
        "fail",
    }
    with pytest.raises(ValueError, match="MissingInputPolicy"):
        hc.MissingInputPolicy("pass")


def test_ast_budgets_are_contract_constants() -> None:
    assert hc.MAX_AST_DEPTH == 16
    assert hc.MAX_AST_NODES == 128


# ------------------------------------------------------------ node shapes


def test_valid_condition_is_accepted() -> None:
    hc.validate_rule_condition(
        {
            "all": [
                {"var": "measurements.true_peak_dbtp"},
                {"<=": [{"var": "measurements.true_peak_dbtp"}, -1.0]},
                {"not": [{"exists": [{"var": "flags.bypass"}]}]},
                {"in": [{"var": "format.codec"}, ["wav", "flac"]]},
                {"any": [{"==": [True, True]}, {">": [2, 1]}]},
            ]
        }
    )


def test_unknown_operator_is_rejected() -> None:
    with pytest.raises(hc.ContractValidationError, match="rule operator"):
        hc.validate_rule_condition({"regex": ["loudness", ".*"]})


def test_multi_key_and_empty_nodes_are_rejected() -> None:
    with pytest.raises(hc.ContractValidationError, match="exactly one operator"):
        hc.validate_rule_condition({">": [1, 2], "<": [2, 1]})
    with pytest.raises(hc.ContractValidationError, match="empty operator"):
        hc.validate_rule_condition({})


def test_var_node_takes_a_path_only_and_never_a_default() -> None:
    with pytest.raises(hc.ContractValidationError):
        hc.validate_rule_condition({"var": ["loudness.lufs", -14.0]})  # JSON-logic default
    with pytest.raises(hc.ContractValidationError):
        hc.validate_rule_condition({"var": ""})
    with pytest.raises(hc.ContractValidationError):
        hc.validate_rule_condition({"var": "Loudness.LUFS"})  # uppercase path


def test_operator_arities_are_frozen() -> None:
    with pytest.raises(hc.ContractValidationError, match="non-empty"):
        hc.validate_rule_condition({"all": []})
    with pytest.raises(hc.ContractValidationError, match="exactly 1"):
        hc.validate_rule_condition({"not": [{"==": [1, 1]}, {"==": [2, 2]}]})
    with pytest.raises(hc.ContractValidationError, match="exactly 2"):
        hc.validate_rule_condition({">": [{"var": "x"}]})
    with pytest.raises(hc.ContractValidationError, match="exactly 2"):
        hc.validate_rule_condition({"in": [{"var": "x"}]})


def test_exists_requires_a_var_node() -> None:
    with pytest.raises(hc.ContractValidationError, match="var node"):
        hc.validate_rule_condition({"exists": ["loudness.lufs"]})


def test_in_requires_a_list_or_var_haystack() -> None:
    with pytest.raises(hc.ContractValidationError, match="list literal or var"):
        hc.validate_rule_condition({"in": [{"var": "x"}, 3]})


def test_list_literals_hold_scalars_only() -> None:
    with pytest.raises(hc.ContractValidationError, match="scalar"):
        hc.validate_rule_condition({"in": [{"var": "x"}, [{"a": 1}]]})


def test_non_canonical_literals_are_rejected() -> None:
    for bad in (float("nan"), float("inf"), {1, 2}):
        with pytest.raises((hc.ContractValidationError, hc.CanonicalizationError)):
            hc.validate_rule_condition({">=": [{"var": "x"}, bad]})


def test_depth_budget_is_enforced() -> None:
    node: object = {"var": "x"}
    for _ in range(hc.MAX_AST_DEPTH - 1):
        node = {"not": [node]}
    hc.validate_rule_condition(node)  # at the limit is fine
    with pytest.raises(hc.ContractValidationError, match="MAX_AST_DEPTH"):
        hc.validate_rule_condition({"not": [node]})


def test_node_budget_is_enforced() -> None:
    wide = {"all": [{"var": f"m.m{i}"} for i in range(hc.MAX_AST_NODES)]}
    with pytest.raises(hc.ContractValidationError, match="MAX_AST_NODES"):
        hc.validate_rule_condition(wide)


# ------------------------------------------------------------- rule record


def test_rule_roundtrip_and_schema_identity() -> None:
    rule = a_rule()
    payload = hc.to_payload(rule)
    assert payload["schema"] == hc.SCHEMA_RULE
    rebuilt = hc.from_payload(hc.Rule, payload)
    assert rebuilt == rule
    assert hc.to_payload(rebuilt) == payload
    assert hc.content_hash(payload) == hc.content_hash(hc.to_payload(rebuilt))


def test_rule_rejects_invalid_condition_at_construction() -> None:
    with pytest.raises(hc.ContractValidationError, match="rule operator"):
        a_rule(condition={"eval": ["1+1"]})


def test_rule_rejects_unknown_schema_version_and_unknown_fields() -> None:
    payload = hc.to_payload(a_rule())
    with pytest.raises(hc.SchemaVersionError):
        hc.from_payload(hc.Rule, {**payload, "schema": "apx.harness.rule/v2"})
    with pytest.raises(hc.ContractValidationError):
        hc.from_payload(hc.Rule, {**payload, "python_source": "1 + 1"})


def test_rules_never_carry_executable_payloads() -> None:
    payload = hc.to_payload(a_rule())
    assert set(payload) == {
        "schema",
        "rule_id",
        "name",
        "description",
        "condition",
        "missing_input_policy",
        "severity",
        "created_at",
    }


def test_soft_kinds_can_reference_rules_only_through_primitives() -> None:
    """The AST itself has no kind authority; enforcement lives in the
    kind->authority interlock (see test_harness_contracts.py) -- a Pattern has
    no way to reference a rule id."""
    fields = {f.name for f in dataclasses.fields(hc.ResolvedPrimitive)}
    assert "rule_ids" in fields  # executable kinds carry bindings...
    soft = {k.value for k in hc.PrimitiveKind} - {k.value for k in hc.RULE_BEARING_KINDS}
    assert "pattern" in soft and "creative_exception" in soft
