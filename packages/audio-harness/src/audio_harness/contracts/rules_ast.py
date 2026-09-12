"""Typed JSON Rule AST and the Rule contract record (PRD sections 8-9; ADR-007).

The AST is *typed JSON*: a closed operator vocabulary with fixed arities,
validated structurally at the contract boundary. The evaluator (P0-06) consumes
exactly this shape. There is no dynamic operator registration, no string
expression language and no escape hatch -- ``eval``/``exec``/subprocess/
filesystem/network are structurally impossible because a rule is data.

Design rules frozen here:

* ``{"var": path}`` takes a plain string path ONLY. Inline defaults are
  forbidden on purpose: a defaulted missing measurement could silently turn a
  "no data" into a PASS.
* ``MissingInputPolicy`` has UNKNOWN / NOT_APPLICABLE / FAIL members and can
  never gain PASS: a missing measurement must not default to PASS.
* Depth and node budgets are contract constants so the evaluator's complexity
  guarantee is fixed by the AST shape, not by evaluator good will.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from .canonical import assert_canonical_data
from .common import FIELD_PATH_RE, _identifier, _non_empty, _timestamp
from .errors import ContractValidationError
from .vocabularies import coerce_enum

#: Maximum nesting depth of a condition AST.
MAX_AST_DEPTH = 16

#: Maximum total node count (operators + var refs + literals) per condition.
MAX_AST_NODES = 128


class RuleOperator(StrEnum):
    """The complete operator vocabulary (P0-06 implements exactly these)."""

    ALL = "all"
    ANY = "any"
    NOT = "not"
    EXISTS = "exists"
    IN = "in"
    EQ = "=="
    NE = "!="
    GT = ">"
    GE = ">="
    LT = "<"
    LE = "<="


class MissingInputPolicy(StrEnum):
    """What a rule yields when a referenced measurement is absent.

    PASS is deliberately unrepresentable: missing data never defaults to a
    pass. The evaluator (P0-06) maps these onto the outcome vocabulary.
    """

    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"
    FAIL = "fail"


class RuleSeverity(StrEnum):
    """How a triggered rule failure is treated downstream."""

    INFO = "info"
    WARNING = "warning"
    BLOCKING = "blocking"


RULE_OPERATORS: frozenset[str] = frozenset(op.value for op in RuleOperator)

#: Presentation-only JSON values allowed as AST leaves.
_SCALAR_TYPES = (bool, int, float, str)


def _validate_literal(value: object, path: str) -> int:
    """Validate a literal leaf; returns its node count (always 1)."""
    if value is None or isinstance(value, _SCALAR_TYPES):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            raise ContractValidationError(f"{path}: NaN/Infinity are not rule literals")
        return 1
    raise ContractValidationError(f"{path}: {type(value).__name__} is not a valid rule literal")


def _is_var_node(node: object) -> bool:
    """A var node is exactly ``{"var": "dotted.path"}`` -- no default argument."""
    return (
        isinstance(node, Mapping)
        and set(node.keys()) == {"var"}
        and isinstance(node["var"], str)
        and bool(FIELD_PATH_RE.match(node["var"]))
    )


def _require_args(
    operator: RuleOperator, args: object, path: str, exact_arity: int
) -> list[object]:
    if not isinstance(args, list):
        raise ContractValidationError(
            f"{path}: operator {operator.value!r} requires a list of arguments"
        )
    if len(args) != exact_arity:
        raise ContractValidationError(
            f"{path}: operator {operator.value!r} requires exactly {exact_arity} "
            f"argument(s), got {len(args)}"
        )
    return args


def _validate_node(raw: object, path: str, depth: int) -> int:
    """Validate one AST node; return the total node count of its subtree."""
    if depth > MAX_AST_DEPTH:
        raise ContractValidationError(f"{path}: rule AST exceeds MAX_AST_DEPTH ({MAX_AST_DEPTH})")
    if isinstance(raw, list):
        total = 0
        for i, item in enumerate(raw):
            if isinstance(item, (list, Mapping)):
                raise ContractValidationError(
                    f"{path}[{i}]: list literals must contain only scalar values"
                )
            total += _validate_literal(item, f"{path}[{i}]")
        return total
    if _is_var_node(raw):
        # A var reference is a leaf: a plain dotted path, never a defaulted
        # lookup. Inline defaults could silently turn missing data into a pass.
        return 1
    if not isinstance(raw, Mapping):
        return _validate_literal(raw, path)
    keys = set(raw.keys())
    if not keys:
        raise ContractValidationError(f"{path}: empty operator object is not a rule node")
    if len(keys) != 1:
        raise ContractValidationError(
            f"{path}: a rule node must have exactly one operator key, "
            f"got {sorted(map(str, keys))!r}"
        )
    operator = coerce_enum(RuleOperator, next(iter(keys)), "rule operator")
    args = raw[next(iter(keys))]
    child_depth = depth + 1

    if operator is RuleOperator.ALL or operator is RuleOperator.ANY:
        if not isinstance(args, list) or not args:
            raise ContractValidationError(
                f"{path}: operator {operator.value!r} requires a non-empty list of condition nodes"
            )
        return 1 + _validate_children(args, path, operator.value, child_depth)
    if operator is RuleOperator.NOT:
        args_list = _require_args(operator, args, path, exact_arity=1)
        return 1 + _validate_node(args_list[0], f"{path}.not[0]", child_depth)
    if operator is RuleOperator.EXISTS:
        args_list = _require_args(operator, args, path, exact_arity=1)
        if not _is_var_node(args_list[0]):
            raise ContractValidationError(f"{path}: exists requires a single var node argument")
        return 1 + _validate_node(args_list[0], f"{path}.exists[0]", child_depth)
    if operator is RuleOperator.IN:
        args_list = _require_args(operator, args, path, exact_arity=2)
        # The haystack must be a list literal or a var reference, never a bare
        # scalar (which would make `in` a disguised equality).
        if not isinstance(args_list[1], list) and not _is_var_node(args_list[1]):
            raise ContractValidationError(
                f"{path}: in requires a list literal or var node as second argument"
            )
        return 1 + _validate_children(args_list, path, "in", child_depth)
    # comparison operators: == != > >= < <=
    args_list = _require_args(operator, args, path, exact_arity=2)
    return 1 + _validate_children(args_list, path, operator.value, child_depth)


def _validate_children(args: list[object], path: str, op_name: str, depth: int) -> int:
    total = 0
    for i, arg in enumerate(args):
        total += _validate_node(arg, f"{path}.{op_name}[{i}]", depth)
    return total


def validate_rule_condition(raw: object, path: str = "$") -> None:
    """Validate a typed JSON rule AST; raise :class:`ContractValidationError`
    on unknown operators, wrong arities, bad var refs, non-canonical literals
    or budget violations."""
    assert_canonical_data(raw, path)
    nodes = _validate_node(raw, path, depth=1)
    if nodes > MAX_AST_NODES:
        raise ContractValidationError(
            f"{path}: rule AST exceeds MAX_AST_NODES ({MAX_AST_NODES}); got {nodes}"
        )


@dataclass(frozen=True)
class Rule:
    """One enforceable domain rule: typed AST + explicit missing-input policy.

    Rules are only reachable from rule-bearing primitives (Standard /
    Constraint / Technique); Pattern/Convention/Preference/CreativeException
    can never reference them (records.RULE_BEARING_KINDS).
    """

    rule_id: str
    name: str
    condition: Mapping[str, object]
    missing_input_policy: MissingInputPolicy
    severity: RuleSeverity
    created_at: str
    description: str = ""

    def __post_init__(self) -> None:
        _identifier(self.rule_id, "rule_id")
        _non_empty(self.name, "rule name")
        if not isinstance(self.description, str):
            raise ContractValidationError("rule description must be a string")
        object.__setattr__(
            self,
            "missing_input_policy",
            coerce_enum(MissingInputPolicy, self.missing_input_policy, "missing input policy"),
        )
        object.__setattr__(
            self, "severity", coerce_enum(RuleSeverity, self.severity, "rule severity")
        )
        _timestamp(self.created_at, "rule.created_at")
        condition = dict(self.condition)
        validate_rule_condition(condition, f"rule({self.rule_id}).condition")
        object.__setattr__(self, "condition", condition)
