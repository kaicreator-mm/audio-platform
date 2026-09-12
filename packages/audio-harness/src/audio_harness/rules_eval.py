"""Deterministic, side-effect-free evaluator for the frozen typed Rule AST (P0-06).

A rule is DATA. This module turns a ``contracts.Rule`` condition plus a
strict-JSON context into one outcome and a complete reason trace. It is pure
computation: no eval/exec, no dynamic operator registration, no I/O, no
imports beyond the stdlib dataclasses/enum/json -- structurally, because a
rule can only reference the closed operator vocabulary frozen in
``contracts.rules_ast`` (P0-02).

Semantics (frozen by ``tests/test_harness_rule_eval.py``):

* Types are strict JSON kinds: ``null`` / ``bool`` / ``number`` (int and float
  are one kind) / ``string`` / ``array`` / ``object``. There is NO coercion:
  ``"1" == 1`` is false, ``True == 1`` is false, ``1 == 1.0`` is true
  (Cedar/CEL-style heterogeneous equality). Ordering across kinds is an
  evaluation ERROR, never a silently-passing comparison.
* A ``var`` lookup either resolves or is MISSING. A missing operand makes the
  enclosing comparison UNKNOWN; UNKNOWN propagates through ``not``/``all``/
  ``any`` with Kleene logic (false dominates ``all``, true dominates ``any``).
  At the top of a ``Rule`` the UNKNOWN truth is mapped through the rule's
  ``MissingInputPolicy`` -- UNKNOWN / NOT_APPLICABLE / FAIL. PASS is
  unrepresentable for missing data. ``exists`` is the only presence probe and
  never triggers the policy.
* A bare ``var`` in condition position is a presence assertion on that input
  (present -> true, missing -> UNKNOWN/policy); its value is never coerced to
  a boolean. A non-boolean literal used as a condition is an ERROR, not a
  truthiness coercion.
* Depth and node budgets (``MAX_AST_DEPTH`` / ``MAX_AST_NODES``) are enforced
  HERE, at evaluation time, on the raw condition: a condition that bypassed
  ``validate_rule_condition`` still cannot hang (iteration stops at the
  budget) or crash (recursion depth is bounded by the depth budget) the
  evaluator. Budget exhaustion and structural violations yield a controlled
  ERROR outcome -- fail-closed, with the offending node path in the trace.
* Determinism: children evaluate in list order, traces are appended in
  evaluation order, values render through ``json.dumps(sort_keys=True)`` and
  no result field depends on context dict ordering. The same (condition,
  context) pair always produces an identical result object.

References read for this design (see the task file's L3 pack): json-logic-js
``logic.js`` (MIT) for operator dispatch and its var-with-default trap we
deliberately reject; OPA decision logs (Apache-2.0) for the audit/replay
shape of the reason trace; CEL langdef (Apache-2.0) for the side-effect-free,
terminating, runtime-checked expression model; Cedar validation docs
(Apache-2.0) for heterogeneous equality (``==`` false across kinds) and
ordering errors, and for ``exists`` as the guarded form of optional access.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from .contracts import (
    MAX_AST_DEPTH,
    MAX_AST_NODES,
    RULE_OPERATORS,
    MissingInputPolicy,
    Rule,
    assert_canonical_data,
)
from .contracts.common import FIELD_PATH_RE

__all__ = [
    "EvaluationContext",
    "PathResolution",
    "RuleEvaluationOutcome",
    "RuleEvaluationResult",
    "RuleTraceEntry",
    "evaluate_condition",
    "evaluate_rule",
]


class RuleEvaluationOutcome(StrEnum):
    """Terminal outcome of one rule evaluation.

    ``PASS`` is the ONLY passing outcome -- consumers that must fail closed
    test ``result.passed``. ``ERROR`` marks an evaluation that could not be
    completed (budget, type mismatch, malformed node) and must always be
    treated as not-a-pass.
    """

    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"
    ERROR = "error"


@dataclass(frozen=True)
class RuleTraceEntry:
    """One line of the reason trace.

    ``status`` is ``"true"`` / ``"false"`` / ``"unknown"`` / ``"error"`` for
    condition nodes and ``"value"`` / ``"unknown"`` / ``"error"`` for operand
    nodes (plain strings so traces serialize into replay logs unchanged).
    """

    node_path: str
    operator: str
    status: str
    detail: str


@dataclass(frozen=True)
class RuleEvaluationResult:
    """Outcome plus the full reason trace of one evaluation."""

    rule_id: str | None
    outcome: RuleEvaluationOutcome
    summary: str
    trace: tuple[RuleTraceEntry, ...]
    missing_policy: MissingInputPolicy | None = None
    missing_policy_applied: bool = False

    @property
    def passed(self) -> bool:
        """Fail-closed view: everything except PASS counts as not passed."""
        return self.outcome is RuleEvaluationOutcome.PASS


@dataclass(frozen=True)
class PathResolution:
    """Result of a dotted-path lookup against the evaluation context."""

    present: bool
    value: object = None
    error: str | None = None


@dataclass(frozen=True)
class EvaluationContext:
    """Strict-JSON evaluation inputs with dotted-path ``var`` resolution.

    The context must be canonical data (no sets, no NaN/Infinity, string keys
    only) so every comparison is deterministic and hashable for replay.
    """

    inputs: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.inputs, Mapping):
            raise TypeError(
                f"evaluation inputs must be a mapping, got {type(self.inputs).__name__}"
            )
        assert_canonical_data(self.inputs, "inputs")

    def resolve(self, path: str) -> PathResolution:
        """Resolve ``"a.b.c"`` against the context.

        A missing key yields ``present=False`` (a missing input). Descending
        into a non-mapping is a context SHAPE error, not a missing input: the
        context does not match the snapshot's declared structure, which must
        fail closed instead of quietly taking the missing-input policy.
        """
        segments = path.split(".")
        node: object = self.inputs
        for index, segment in enumerate(segments):
            if not isinstance(node, Mapping):
                here = ".".join(segments[:index]) or "<root>"
                return PathResolution(
                    present=False,
                    error=(
                        f"context shape error at '{here}': cannot descend into "
                        f"{type(node).__name__} while resolving '{path}'"
                    ),
                )
            if segment not in node:
                return PathResolution(present=False)
            node = node[segment]
        return PathResolution(present=True, value=node)


# ----------------------------------------------------------------- internals


class _NodeTruth(StrEnum):
    """Three-valued plus error truth of a condition node."""

    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"
    ERROR = "error"


class _Budget:
    """Node budget enforced during the walk (MAX_AST_NODES)."""

    __slots__ = ("nodes",)

    def __init__(self) -> None:
        self.nodes = 0

    @property
    def exhausted(self) -> bool:
        return self.nodes > MAX_AST_NODES

    def spend(self, path: str, count: int) -> str | None:
        self.nodes += count
        if self.nodes > MAX_AST_NODES:
            return f"node budget exceeded at {path} (MAX_AST_NODES={MAX_AST_NODES})"
        return None


@dataclass
class _Walk:
    """Mutable per-evaluation state."""

    ctx: EvaluationContext
    budget: _Budget
    entries: list[RuleTraceEntry] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _OperandResult:
    """Outcome of evaluating a value operand (var, literal or operator node)."""

    state: str  # "value" | "missing" | "error"
    value: object = None
    operator: str = "literal"
    var_path: str = ""


_POLICY_OUTCOME: dict[MissingInputPolicy, RuleEvaluationOutcome] = {
    MissingInputPolicy.UNKNOWN: RuleEvaluationOutcome.UNKNOWN,
    MissingInputPolicy.NOT_APPLICABLE: RuleEvaluationOutcome.NOT_APPLICABLE,
    MissingInputPolicy.FAIL: RuleEvaluationOutcome.FAIL,
}

_ORDERING: dict[str, object] = {
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
}


def _kind(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (list, tuple)):
        return "array"
    if isinstance(value, Mapping):
        return "object"
    return type(value).__name__


def _render(value: object) -> str:
    """Deterministic rendering for trace details (never throws)."""
    if isinstance(value, tuple):
        value = list(value)
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return repr(value)


def _strict_eq(left: object, right: object) -> bool:
    """Heterogeneous equality: cross-kind is false, never a coercion."""
    kind_left, kind_right = _kind(left), _kind(right)
    if kind_left != kind_right:
        return False
    if kind_left == "array":
        assert isinstance(left, (list, tuple)) and isinstance(right, (list, tuple))
        seq_left, seq_right = list(left), list(right)
        return len(seq_left) == len(seq_right) and all(
            _strict_eq(a, b) for a, b in zip(seq_left, seq_right, strict=True)
        )
    if kind_left == "object":
        assert isinstance(left, Mapping) and isinstance(right, Mapping)
        if set(left.keys()) != set(right.keys()):
            return False
        return all(_strict_eq(left[key], right[key]) for key in left)
    return bool(left == right)


def _error(walk: _Walk, path: str, operator: str, detail: str) -> _NodeTruth:
    walk.entries.append(RuleTraceEntry(path, operator, "error", detail))
    return _NodeTruth.ERROR


def _invert(truth: _NodeTruth) -> _NodeTruth:
    return {
        _NodeTruth.TRUE: _NodeTruth.FALSE,
        _NodeTruth.FALSE: _NodeTruth.TRUE,
        _NodeTruth.UNKNOWN: _NodeTruth.UNKNOWN,
        _NodeTruth.ERROR: _NodeTruth.ERROR,
    }[truth]


def _eval_var(value: object, path: str, walk: _Walk) -> _OperandResult:
    """Evaluate ``{"var": "dotted.path"}`` -- presence, never defaults."""
    if not isinstance(value, str) or not FIELD_PATH_RE.match(value):
        _malformed_var(value, path, walk)
        return _OperandResult("error", operator="var")
    resolution = walk.ctx.resolve(value)
    if resolution.error is not None:
        walk.entries.append(RuleTraceEntry(path, "var", "error", resolution.error))
        return _OperandResult("error", operator="var", var_path=value)
    if not resolution.present:
        walk.missing.append(value)
        walk.entries.append(RuleTraceEntry(path, "var", "unknown", f"var '{value}' is missing"))
        return _OperandResult("missing", operator="var", var_path=value)
    walk.entries.append(
        RuleTraceEntry(path, "var", "value", f"var '{value}' = {_render(resolution.value)}")
    )
    return _OperandResult("value", resolution.value, "var", value)


def _malformed_var(value: object, path: str, walk: _Walk) -> None:
    detail = (
        f"malformed var node at {path}: var takes a plain dotted path, "
        f"got {_render(value)} (inline defaults are forbidden)"
    )
    walk.entries.append(RuleTraceEntry(path, "var", "error", detail))


def _eval_operand(node: object, path: str, depth: int, walk: _Walk) -> _OperandResult:
    """Evaluate a value operand. Exactly one owner spends each AST node."""
    entries = walk.entries
    if isinstance(node, Mapping):
        keys = list(node.keys())
        if len(keys) == 1 and keys[0] == "var":
            budget_error = walk.budget.spend(path, 1)
            if budget_error is not None:
                entries.append(RuleTraceEntry(path, "var", "error", budget_error))
                return _OperandResult("error", operator="var")
            return _eval_var(node["var"], path, walk)
        if len(keys) == 1 and keys[0] in RULE_OPERATORS:
            # An operator node used as a value: evaluate as a condition and
            # use its truth (e.g. {"==": [{"<": [1, 2]}, True]}).
            truth = _eval_condition(node, path, depth, walk)
            if truth is _NodeTruth.TRUE:
                return _OperandResult("value", True, str(keys[0]))
            if truth is _NodeTruth.FALSE:
                return _OperandResult("value", False, str(keys[0]))
            if truth is _NodeTruth.UNKNOWN:
                return _OperandResult("missing", operator=str(keys[0]))
            return _OperandResult("error", operator=str(keys[0]))
        if len(keys) == 1:
            budget_error = walk.budget.spend(path, 1)
            detail = (
                budget_error or f"unknown operator {keys[0]!r} at {path} (vocabulary is frozen)"
            )
            entries.append(RuleTraceEntry(path, str(keys[0]), "error", detail))
            return _OperandResult("error")
        budget_error = walk.budget.spend(path, 1)
        detail = budget_error or (
            f"malformed rule node at {path}: expected exactly one operator key"
        )
        entries.append(RuleTraceEntry(path, "node", "error", detail))
        return _OperandResult("error")
    if isinstance(node, list):
        budget_error = walk.budget.spend(path, len(node))
        if budget_error is not None:
            entries.append(RuleTraceEntry(path, "literal", "error", budget_error))
            return _OperandResult("error")
        for index, item in enumerate(node):
            if isinstance(item, (Mapping, list)):
                detail = f"{path}[{index}]: list literals hold scalars only"
                entries.append(RuleTraceEntry(path, "literal", "error", detail))
                return _OperandResult("error")
        entries.append(RuleTraceEntry(path, "literal", "value", f"literal {_render(node)}"))
        return _OperandResult("value", list(node))
    budget_error = walk.budget.spend(path, 1)
    if budget_error is not None:
        entries.append(RuleTraceEntry(path, "literal", "error", budget_error))
        return _OperandResult("error")
    entries.append(RuleTraceEntry(path, "literal", "value", f"literal {_render(node)}"))
    return _OperandResult("value", node)


def _condition_from_operand(operand: _OperandResult, path: str, walk: _Walk) -> _NodeTruth:
    """Coerce an operand to a condition truth.

    A bare ``var`` in condition position is a PRESENCE assertion on the
    referenced input (the guard shape used by the contract's canonical rules):
    present -> TRUE whatever the value kind, missing -> UNKNOWN (policy),
    shape error -> ERROR. The var's VALUE is never truthed -- value decisions
    must be explicit (``==`` / ``in`` / ``exists``). A non-boolean literal
    used as a condition is an authoring error and fails closed.
    """
    if operand.state == "error":
        return _NodeTruth.ERROR
    if operand.state == "missing":
        return _NodeTruth.UNKNOWN
    if operand.operator == "var":
        return _NodeTruth.TRUE
    if isinstance(operand.value, bool):
        return _NodeTruth.TRUE if operand.value else _NodeTruth.FALSE
    detail = (
        f"not a boolean condition at {path}: literal {_render(operand.value)} "
        f"({_kind(operand.value)}); use a var, exists or a comparison"
    )
    return _error(walk, path, operand.operator, detail)


def _eval_condition(node: object, path: str, depth: int, walk: _Walk) -> _NodeTruth:
    """Evaluate a condition node. Returns a _NodeTruth; appends trace entries."""
    if depth > MAX_AST_DEPTH:
        return _error(
            walk,
            path,
            "node",
            f"depth budget exceeded at {path} (MAX_AST_DEPTH={MAX_AST_DEPTH})",
        )
    if isinstance(node, Mapping):
        keys = list(node.keys())
        if len(keys) == 1 and keys[0] in RULE_OPERATORS:
            return _eval_operator(node, str(keys[0]), path, depth, walk)
        return _condition_from_operand(_eval_operand(node, path, depth, walk), path, walk)
    return _condition_from_operand(_eval_operand(node, path, depth, walk), path, walk)


def _eval_operator(
    node: Mapping[str, object], op: str, path: str, depth: int, walk: _Walk
) -> _NodeTruth:
    entries = walk.entries
    budget_error = walk.budget.spend(path, 1)
    if budget_error is not None:
        entries.append(RuleTraceEntry(path, op, "error", budget_error))
        return _NodeTruth.ERROR
    args = node[op]
    child_depth = depth + 1

    if op in ("all", "any"):
        if not isinstance(args, list) or not args:
            return _error(
                walk,
                path,
                op,
                f"operator {op!r} at {path} requires a non-empty list of conditions",
            )
        truths: list[_NodeTruth] = []
        for index, child in enumerate(args):
            truths.append(_eval_condition(child, f"{path}.{op}[{index}]", child_depth, walk))
            if walk.budget.exhausted:
                break
        return _merge(op, truths, path, walk)

    if op == "not":
        if not isinstance(args, list) or len(args) != 1:
            arity = len(args) if isinstance(args, list) else "non-list"
            return _error(
                walk,
                path,
                op,
                f"operator 'not' at {path} requires exactly 1 argument, got {arity}",
            )
        inner = _eval_condition(args[0], f"{path}.not[0]", child_depth, walk)
        result = _invert(inner)
        entries.append(
            RuleTraceEntry(path, op, result.value, f"not[{inner.value}] -> {result.value}")
        )
        return result

    if op == "exists":
        if not isinstance(args, list) or len(args) != 1:
            arity = len(args) if isinstance(args, list) else "non-list"
            return _error(
                walk,
                path,
                op,
                f"operator 'exists' at {path} requires exactly 1 argument, got {arity}",
            )
        return _eval_exists(args[0], path, child_depth, walk)

    if op == "in":
        if not isinstance(args, list) or len(args) != 2:
            arity = len(args) if isinstance(args, list) else "non-list"
            return _error(
                walk,
                path,
                op,
                f"operator 'in' at {path} requires exactly 2 argument(s), got {arity}",
            )
        needle = _eval_operand(args[0], f"{path}.in[0]", child_depth, walk)
        haystack = _eval_operand(args[1], f"{path}.in[1]", child_depth, walk)
        if needle.state == "error" or haystack.state == "error":
            return _NodeTruth.ERROR
        if haystack.state == "value" and not isinstance(haystack.value, (list, tuple)):
            # A known kind error dominates a missing needle: fail closed.
            return _error(
                walk,
                path,
                op,
                f"'in' at {path} requires a list haystack, got {_kind(haystack.value)}",
            )
        if needle.state == "missing" or haystack.state == "missing":
            entries.append(
                RuleTraceEntry(path, op, "unknown", f"'in' at {path} has a missing operand")
            )
            return _NodeTruth.UNKNOWN
        assert isinstance(haystack.value, (list, tuple))
        found = any(_strict_eq(needle.value, item) for item in haystack.value)
        status = "true" if found else "false"
        entries.append(
            RuleTraceEntry(
                path,
                op,
                status,
                f"in({_render(needle.value)}, {_render(list(haystack.value))}) -> {status}",
            )
        )
        return _NodeTruth.TRUE if found else _NodeTruth.FALSE

    if not isinstance(args, list) or len(args) != 2:
        arity = len(args) if isinstance(args, list) else "non-list"
        return _error(
            walk,
            path,
            op,
            f"operator {op!r} at {path} requires exactly 2 argument(s), got {arity}",
        )
    left = _eval_operand(args[0], f"{path}.{op}[0]", child_depth, walk)
    right = _eval_operand(args[1], f"{path}.{op}[1]", child_depth, walk)
    if left.state == "error" or right.state == "error":
        return _NodeTruth.ERROR
    if left.state == "missing" or right.state == "missing":
        entries.append(RuleTraceEntry(path, op, "unknown", f"{op} at {path} has a missing operand"))
        return _NodeTruth.UNKNOWN
    return _compare(op, left.value, right.value, path, walk)


def _eval_exists(target: object, path: str, depth: int, walk: _Walk) -> _NodeTruth:
    """``exists`` is a pure presence probe: never UNKNOWN, never a policy."""
    var_path = f"{path}.exists[0]"
    if not (isinstance(target, Mapping) and list(target.keys()) == ["var"]):
        return _error(walk, path, "exists", f"exists at {path} requires a single var node argument")
    budget_error = walk.budget.spend(var_path, 1)
    if budget_error is not None:
        return _error(walk, var_path, "var", budget_error)
    referenced = target["var"]
    if not isinstance(referenced, str) or not FIELD_PATH_RE.match(referenced):
        return _error(
            walk,
            var_path,
            "var",
            f"malformed var node at {var_path}: {_render(referenced)}",
        )
    resolution = walk.ctx.resolve(referenced)
    if resolution.error is not None:
        return _error(walk, var_path, "var", resolution.error)
    present = resolution.present
    status = "true" if present else "false"
    detail = f"var '{referenced}' exists" if present else f"var '{referenced}' is missing"
    walk.entries.append(RuleTraceEntry(var_path, "var", status, detail))
    result = _NodeTruth.TRUE if present else _NodeTruth.FALSE
    walk.entries.append(
        RuleTraceEntry(path, "exists", status, f"exists('{referenced}') -> {status}")
    )
    return result


def _compare(op: str, left: object, right: object, path: str, walk: _Walk) -> _NodeTruth:
    if op == "==":
        result = _strict_eq(left, right)
    elif op == "!=":
        result = not _strict_eq(left, right)
    else:
        kind_left, kind_right = _kind(left), _kind(right)
        orderable = (kind_left == "number" and kind_right == "number") or (
            kind_left == "string" and kind_right == "string"
        )
        if not orderable:
            return _error(
                walk,
                path,
                op,
                f"type mismatch at {path}: cannot order {kind_left} with "
                f"{kind_right} ({_render(left)} vs {_render(right)})",
            )
        result = bool(_ORDERING[op](left, right))  # type: ignore[operator]
    status = "true" if result else "false"
    detail = f"{op}({_render(left)}, {_render(right)}) -> {status}"
    walk.entries.append(RuleTraceEntry(path, op, status, detail))
    return _NodeTruth.TRUE if result else _NodeTruth.FALSE


def _merge(op: str, truths: list[_NodeTruth], path: str, walk: _Walk) -> _NodeTruth:
    """Kleene merge with error absorption: false dominates all, true dominates any."""
    if op == "all":
        if _NodeTruth.FALSE in truths:
            result = _NodeTruth.FALSE
        elif _NodeTruth.ERROR in truths:
            result = _NodeTruth.ERROR
        elif _NodeTruth.UNKNOWN in truths:
            result = _NodeTruth.UNKNOWN
        else:
            result = _NodeTruth.TRUE
    else:
        if _NodeTruth.TRUE in truths:
            result = _NodeTruth.TRUE
        elif _NodeTruth.ERROR in truths:
            result = _NodeTruth.ERROR
        elif _NodeTruth.UNKNOWN in truths:
            result = _NodeTruth.UNKNOWN
        else:
            result = _NodeTruth.FALSE
    status = result.value
    detail = f"{op}({len(truths)} condition(s)) -> {status}"
    walk.entries.append(RuleTraceEntry(path, op, status, detail))
    return result


# --------------------------------------------------------------- public API


def _prepare(inputs: Mapping[str, object]) -> _Walk:
    return _Walk(EvaluationContext(inputs), _Budget())


def _finish(
    truth: _NodeTruth, walk: _Walk, rule_id: str | None, policy: MissingInputPolicy | None
) -> RuleEvaluationResult:
    entries = tuple(walk.entries)
    if truth is _NodeTruth.TRUE:
        return RuleEvaluationResult(
            rule_id, RuleEvaluationOutcome.PASS, "condition is true", entries, policy
        )
    if truth is _NodeTruth.FALSE:
        return RuleEvaluationResult(
            rule_id, RuleEvaluationOutcome.FAIL, "condition is false", entries, policy
        )
    if truth is _NodeTruth.UNKNOWN:
        missing_text = ", ".join(dict.fromkeys(walk.missing))
        if policy is None:
            return RuleEvaluationResult(
                rule_id,
                RuleEvaluationOutcome.UNKNOWN,
                f"unresolved missing input(s): {missing_text}",
                entries,
                None,
                False,
            )
        outcome = _POLICY_OUTCOME[policy]
        return RuleEvaluationResult(
            rule_id,
            outcome,
            (
                f"missing input(s) {missing_text} mapped to '{outcome.value}' "
                f"by policy '{policy.value}'"
            ),
            entries,
            policy,
            True,
        )
    first_error = next((entry for entry in entries if entry.status == "error"), None)
    summary = (
        f"evaluation error: {first_error.node_path}: {first_error.detail}"
        if first_error is not None
        else "evaluation error"
    )
    return RuleEvaluationResult(rule_id, RuleEvaluationOutcome.ERROR, summary, entries, policy)


def evaluate_condition(condition: object, inputs: Mapping[str, object]) -> RuleEvaluationResult:
    """Evaluate a raw condition AST against ``inputs``.

    Total and fail-closed: any structural violation, budget overrun or type
    mismatch yields an ``ERROR`` outcome with the offending node path in the
    trace -- never an exception from the evaluation path and never a PASS.
    Missing inputs surface as ``UNKNOWN`` (no policy to apply).
    """
    walk = _prepare(inputs)
    truth = _eval_condition(condition, "$", 1, walk)
    return _finish(truth, walk, rule_id=None, policy=None)


def evaluate_rule(rule: Rule, inputs: Mapping[str, object]) -> RuleEvaluationResult:
    """Evaluate a frozen ``contracts.Rule`` against ``inputs``.

    The rule's ``missing_input_policy`` maps an unresolved missing input onto
    UNKNOWN / NOT_APPLICABLE / FAIL -- never PASS. Errors are fail-closed
    ``ERROR`` outcomes regardless of policy. Raises ``TypeError`` only for
    API misuse (non-Rule / non-mapping arguments).
    """
    if not isinstance(rule, Rule):
        raise TypeError(f"evaluate_rule expects a contracts Rule, got {type(rule).__name__}")
    walk = _prepare(inputs)
    truth = _eval_condition(rule.condition, "$", 1, walk)
    return _finish(truth, walk, rule_id=rule.rule_id, policy=rule.missing_input_policy)
