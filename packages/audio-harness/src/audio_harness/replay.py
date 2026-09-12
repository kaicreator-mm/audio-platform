"""Harness replay: deterministic baseline-vs-candidate rule re-execution (P0-14).

Replay answers ONE question: for the SAME canonical case inputs, do two pinned
snapshots produce the same rule DECISIONS? It re-runs the frozen P0-06
evaluator (``rules_eval.evaluate_rule`` -- there is no second evaluator) over
every case under the baseline and the candidate snapshot, then diffs the
outcomes at decision level. It is a DRY RUN by construction:

* snapshots are loaded through :func:`audio_harness.aliasing.verify_pinned_snapshot`
  -- by ``HarnessPin.snapshot_id`` with the content hash re-verified -- so an
  alias move, a newer compilation of the same version or a tampered/missing
  snapshot can never silently swap what a replay runs against (ADR-005);
* the unit of work is only read (``snapshots.get``); no registry record, asset
  or artifact is created or modified;
* the report is a pure function of (pins, snapshot content, case set): no
  wall-clock timestamp enters it, so two runs over the same inputs are
  byte-identical. Snapshot metadata such as ``compiled_at`` is pinned content,
  not execution time, and the DIFF compares decision content only.

Report shape (``report_payload`` / ``report_from_payload``)::

    {"schema": "apx.harness.replay-report/v1",
     "replay_id": ..., "package_id": ..., "case_set_hash": ...,
     "baseline": {...snapshot identity...}, "candidate": {...},
     "baseline_decisions": [{"case_id", "decisions": [{"rule_id","outcome","summary"}]}],
     "candidate_decisions": [...],
     "diffs": [{"case_id","rule_id","kind","baseline_outcome","candidate_outcome"}],
     "report_hash": <sha256 over the payload minus report_hash>}

The diff kinds are ``outcome_changed`` (rule present on both sides, decision
moved), ``rule_added`` (candidate-only rule) and ``rule_removed``
(baseline-only rule); diffs are sorted by ``(case_id, rule_id)``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from enum import StrEnum

from .aliasing import HarnessPin, verify_pinned_snapshot
from .contracts import (
    ContractValidationError,
    HarnessSnapshot,
    Rule,
    assert_canonical_data,
    canonical_json_bytes,
    content_hash,
)
from .contracts.common import IDENTIFIER_RE
from .persistence.ports import HarnessRegistryUnitOfWork
from .rules_eval import RuleEvaluationOutcome, evaluate_rule

__all__ = [
    "REPLAY_CASES_SCHEMA",
    "REPLAY_REPORT_SCHEMA",
    "ReplayCase",
    "ReplayCaseDecisions",
    "ReplayCaseDiff",
    "ReplayDiffKind",
    "ReplayRunReport",
    "ReplayRunSpec",
    "ReplayRuleDecision",
    "ReplaySnapshotIdentity",
    "canonical_report_bytes",
    "case_set_hash",
    "evaluate_rule",
    "load_case_set",
    "report_from_payload",
    "report_payload",
    "replay_against_snapshot",
    "run_replay",
]

#: Payload schema identities (stable, versioned; not part of the frozen
#: P0-02 contract surface -- replay owns its own serialization).
REPLAY_CASES_SCHEMA = "apx.harness.replay-cases/v1"
REPLAY_REPORT_SCHEMA = "apx.harness.replay-report/v1"


# ------------------------------------------------------------ domain model


class ReplayDiffKind(StrEnum):
    """How one rule's decision differs between baseline and candidate."""

    OUTCOME_CHANGED = "outcome_changed"
    RULE_ADDED = "rule_added"
    RULE_REMOVED = "rule_removed"


@dataclass(frozen=True)
class ReplayCase:
    """One replay input: a strict-JSON evaluation context.

    ``inputs`` is exactly what ``rules_eval`` consumes (dotted-path ``var``
    lookups). Canonicality is enforced at construction so a case is hashable
    payload data, never live state.
    """

    case_id: str
    description: str = ""
    inputs: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.case_id, str) or not IDENTIFIER_RE.match(self.case_id):
            raise ContractValidationError(
                f"case_id must be a lowercase dotted identifier, got {self.case_id!r}"
            )
        if not isinstance(self.description, str):
            raise ContractValidationError("case description must be a string")
        if not isinstance(self.inputs, Mapping):
            raise ContractValidationError(
                f"case {self.case_id}: inputs must be a mapping, got {type(self.inputs).__name__}"
            )
        assert_canonical_data(dict(self.inputs), f"case({self.case_id}).inputs")
        object.__setattr__(self, "inputs", dict(self.inputs))


@dataclass(frozen=True)
class ReplayRuleDecision:
    """One rule's terminal decision under one snapshot (outcome + reason)."""

    rule_id: str
    outcome: str
    summary: str


@dataclass(frozen=True)
class ReplayCaseDecisions:
    """All decisions of one snapshot for one case, in snapshot rule order."""

    case_id: str
    decisions: tuple[ReplayRuleDecision, ...]


@dataclass(frozen=True)
class ReplaySnapshotIdentity:
    """The pinned snapshot identity a report side ran against."""

    snapshot_id: str
    version_id: str
    content_hash: str
    compiler_version: str
    compiled_at: str


@dataclass(frozen=True)
class ReplayCaseDiff:
    """One decision-level difference between the two sides."""

    case_id: str
    rule_id: str
    kind: ReplayDiffKind
    baseline_outcome: str | None
    candidate_outcome: str | None


@dataclass(frozen=True)
class ReplayRunSpec:
    """The replay request: two pins of one package plus the case set."""

    replay_id: str
    package_id: str
    baseline: HarnessPin
    candidate: HarnessPin
    cases: tuple[ReplayCase, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.replay_id, str) or not IDENTIFIER_RE.match(self.replay_id):
            raise ContractValidationError(
                f"replay_id must be a lowercase dotted identifier, got {self.replay_id!r}"
            )
        if not isinstance(self.package_id, str) or not IDENTIFIER_RE.match(self.package_id):
            raise ContractValidationError(
                f"package_id must be a lowercase dotted identifier, got {self.package_id!r}"
            )
        for side in ("baseline", "candidate"):
            pin = getattr(self, side)
            if not isinstance(pin, HarnessPin):
                raise ContractValidationError(f"{side} must be a HarnessPin")
            if pin.package_id != self.package_id:
                raise ContractValidationError(
                    f"{side} pin belongs to {pin.package_id}, replay is for "
                    f"{self.package_id} (a replay compares snapshots of ONE package)"
                )
        if not self.cases:
            raise ContractValidationError("a replay needs at least one case")
        seen: set[str] = set()
        for case in self.cases:
            if not isinstance(case, ReplayCase):
                raise ContractValidationError("cases must be ReplayCase records")
            if case.case_id in seen:
                raise ContractValidationError(f"duplicate replay case {case.case_id}")
            seen.add(case.case_id)


@dataclass(frozen=True)
class ReplayRunReport:
    """Deterministic baseline-vs-candidate report (no execution timestamp).

    ``report_hash`` covers the canonical payload minus itself, so a consumer
    can re-verify a stored report byte-for-byte.
    """

    replay_id: str
    package_id: str
    case_set_hash: str
    baseline: ReplaySnapshotIdentity
    candidate: ReplaySnapshotIdentity
    baseline_decisions: tuple[ReplayCaseDecisions, ...]
    candidate_decisions: tuple[ReplayCaseDecisions, ...]
    diffs: tuple[ReplayCaseDiff, ...]
    report_hash: str = ""

    def __post_init__(self) -> None:
        if not self.report_hash:
            payload = _report_payload(self, with_hash=False)
            object.__setattr__(self, "report_hash", content_hash(payload))

    @property
    def has_regressions(self) -> bool:
        """True iff any decision moved between the two pinned sides."""
        return bool(self.diffs)


# --------------------------------------------------------------- execution


def _decisions_for_rules(
    rules: tuple[Rule, ...], inputs: Mapping[str, object]
) -> tuple[ReplayRuleDecision, ...]:
    decisions: list[ReplayRuleDecision] = []
    for rule in rules:
        result = evaluate_rule(rule, inputs)
        decisions.append(
            ReplayRuleDecision(
                rule_id=rule.rule_id,
                outcome=result.outcome.value
                if isinstance(result.outcome, RuleEvaluationOutcome)
                else str(result.outcome),
                summary=result.summary,
            )
        )
    return tuple(decisions)


def replay_against_snapshot(
    snapshot: HarnessSnapshot,
    cases: tuple[ReplayCase, ...],
) -> tuple[ReplayCaseDecisions, ...]:
    """Evaluate every snapshot rule against every case (pure, read-only)."""
    return tuple(
        ReplayCaseDecisions(
            case_id=case.case_id,
            decisions=_decisions_for_rules(snapshot.rules, case.inputs),
        )
        for case in cases
    )


def _diff_cases(
    cases: tuple[ReplayCase, ...],
    baseline: tuple[ReplayCaseDecisions, ...],
    candidate: tuple[ReplayCaseDecisions, ...],
) -> tuple[ReplayCaseDiff, ...]:
    baseline_by_case = {run.case_id: run for run in baseline}
    candidate_by_case = {run.case_id: run for run in candidate}
    diffs: list[ReplayCaseDiff] = []
    for case in cases:
        base = baseline_by_case[case.case_id]
        cand = candidate_by_case[case.case_id]
        base_outcomes = {d.rule_id: d.outcome for d in base.decisions}
        cand_outcomes = {d.rule_id: d.outcome for d in cand.decisions}
        for rule_id in sorted(set(base_outcomes) | set(cand_outcomes)):
            base_outcome = base_outcomes.get(rule_id)
            cand_outcome = cand_outcomes.get(rule_id)
            if base_outcome is None and cand_outcome is not None:
                kind = ReplayDiffKind.RULE_ADDED
            elif cand_outcome is None and base_outcome is not None:
                kind = ReplayDiffKind.RULE_REMOVED
            elif base_outcome != cand_outcome:
                kind = ReplayDiffKind.OUTCOME_CHANGED
            else:
                continue
            diffs.append(ReplayCaseDiff(case.case_id, rule_id, kind, base_outcome, cand_outcome))
    return tuple(sorted(diffs, key=lambda d: (d.case_id, d.rule_id)))


def _side_identity(snapshot: HarnessSnapshot) -> ReplaySnapshotIdentity:
    if snapshot.content_hash is None:  # pragma: no cover - records always hash
        raise ContractValidationError("snapshot has no content hash")
    return ReplaySnapshotIdentity(
        snapshot_id=snapshot.snapshot_id,
        version_id=snapshot.version_id,
        content_hash=snapshot.content_hash,
        compiler_version=snapshot.compiler_version,
        compiled_at=snapshot.compiled_at,
    )


def run_replay(spec: ReplayRunSpec, uow: HarnessRegistryUnitOfWork) -> ReplayRunReport:
    """Execute one replay: verify both pins, re-evaluate, diff.

    Fail-closed: a missing snapshot, a hash mismatch or registry tampering
    raises the :mod:`audio_harness.aliasing` resolution errors BEFORE any
    evaluation happens. The unit of work is read-only (``snapshots.get`` via
    ``verify_pinned_snapshot``); nothing is committed.
    """
    baseline_snapshot = verify_pinned_snapshot(uow, spec.baseline)
    candidate_snapshot = verify_pinned_snapshot(uow, spec.candidate)
    baseline_runs = replay_against_snapshot(baseline_snapshot, spec.cases)
    candidate_runs = replay_against_snapshot(candidate_snapshot, spec.cases)
    diffs = _diff_cases(spec.cases, baseline_runs, candidate_runs)
    return ReplayRunReport(
        replay_id=spec.replay_id,
        package_id=spec.package_id,
        case_set_hash=case_set_hash(spec.cases),
        baseline=_side_identity(baseline_snapshot),
        candidate=_side_identity(candidate_snapshot),
        baseline_decisions=baseline_runs,
        candidate_decisions=candidate_runs,
        diffs=diffs,
    )


# -------------------------------------------------------------- case sets


def case_set_hash(cases: tuple[ReplayCase, ...]) -> str:
    """Stable content hash over the canonical case list (order is content)."""
    return content_hash([_case_payload(case) for case in cases])


def _case_payload(case: ReplayCase) -> dict[str, object]:
    return {
        "case_id": case.case_id,
        "description": case.description,
        "inputs": dict(case.inputs),
    }


def load_case_set(payload: Mapping[str, object]) -> tuple[ReplayCase, ...]:
    """Load the canonical case-set fixture format (fail-closed).

    Expected shape: ``{"schema": "apx.harness.replay-cases/v1",
    "package_id": ..., "cases": [{"case_id", "description", "inputs"}]}``.
    Unknown fields, foreign schema identities, duplicate/empty case lists and
    non-canonical inputs are rejected.
    """
    if not isinstance(payload, Mapping):
        raise ContractValidationError("case set payload must be a mapping")
    if payload.get("schema") != REPLAY_CASES_SCHEMA:
        raise ContractValidationError(
            f"case set schema identity must be {REPLAY_CASES_SCHEMA!r}, "
            f"got {payload.get('schema')!r}"
        )
    package_id = payload.get("package_id")
    if not isinstance(package_id, str) or not IDENTIFIER_RE.match(package_id):
        raise ContractValidationError(
            f"case set package_id must be an identifier, got {package_id!r}"
        )
    allowed = {"schema", "package_id", "cases"}
    unknown = set(payload) - allowed
    if unknown:
        raise ContractValidationError(f"case set has unknown field(s) {sorted(unknown)}")
    raw_cases = payload.get("cases")
    if not isinstance(raw_cases, (list, tuple)) or not raw_cases:
        raise ContractValidationError("case set must carry a non-empty list of cases")
    cases = tuple(
        ReplayCase(
            case_id=case.get("case_id"),  # type: ignore[arg-type]
            description=case.get("description", ""),  # type: ignore[arg-type]
            inputs=case.get("inputs", {}),  # type: ignore[arg-type]
        )
        for case in raw_cases
        if isinstance(case, Mapping)
    )
    if len(cases) != len(raw_cases):
        raise ContractValidationError("every case must be a mapping")
    seen: set[str] = set()
    for case in cases:
        if case.case_id in seen:
            raise ContractValidationError(f"duplicate replay case {case.case_id}")
        seen.add(case.case_id)
    return cases


# ------------------------------------------------------- report payloads


def _side_payload(side: ReplaySnapshotIdentity) -> dict[str, object]:
    return {
        "snapshot_id": side.snapshot_id,
        "version_id": side.version_id,
        "content_hash": side.content_hash,
        "compiler_version": side.compiler_version,
        "compiled_at": side.compiled_at,
    }


def _decisions_payload(runs: tuple[ReplayCaseDecisions, ...]) -> list[dict[str, object]]:
    return [
        {
            "case_id": run.case_id,
            "decisions": [
                {"rule_id": d.rule_id, "outcome": d.outcome, "summary": d.summary}
                for d in run.decisions
            ],
        }
        for run in runs
    ]


def _diffs_payload(diffs: tuple[ReplayCaseDiff, ...]) -> list[dict[str, object]]:
    return [
        {
            "case_id": d.case_id,
            "rule_id": d.rule_id,
            "kind": d.kind.value,
            "baseline_outcome": d.baseline_outcome,
            "candidate_outcome": d.candidate_outcome,
        }
        for d in diffs
    ]


def _report_payload(report: ReplayRunReport, *, with_hash: bool) -> dict[str, object]:
    payload: dict[str, object] = {
        "schema": REPLAY_REPORT_SCHEMA,
        "replay_id": report.replay_id,
        "package_id": report.package_id,
        "case_set_hash": report.case_set_hash,
        "baseline": _side_payload(report.baseline),
        "candidate": _side_payload(report.candidate),
        "baseline_decisions": _decisions_payload(report.baseline_decisions),
        "candidate_decisions": _decisions_payload(report.candidate_decisions),
        "diffs": _diffs_payload(report.diffs),
    }
    if with_hash:
        payload["report_hash"] = report.report_hash
    return payload


def report_payload(report: ReplayRunReport) -> dict[str, object]:
    """The canonical report payload (includes ``report_hash``)."""
    return _report_payload(report, with_hash=True)


def canonical_report_bytes(report: ReplayRunReport) -> bytes:
    """Deterministic serialization: the ONLY bytes a replay report emits."""
    return canonical_json_bytes(report_payload(report))


def _side_from_payload(payload: Mapping[str, object]) -> ReplaySnapshotIdentity:
    return ReplaySnapshotIdentity(
        snapshot_id=str(payload["snapshot_id"]),
        version_id=str(payload["version_id"]),
        content_hash=str(payload["content_hash"]),
        compiler_version=str(payload["compiler_version"]),
        compiled_at=str(payload["compiled_at"]),
    )


def report_from_payload(payload: Mapping[str, object]) -> ReplayRunReport:
    """Rebuild a report from its payload, re-verifying the report hash."""
    if not isinstance(payload, Mapping):
        raise ContractValidationError("report payload must be a mapping")
    if payload.get("schema") != REPLAY_REPORT_SCHEMA:
        raise ContractValidationError(
            f"report schema identity must be {REPLAY_REPORT_SCHEMA!r}, "
            f"got {payload.get('schema')!r}"
        )
    expected_fields = {f.name for f in fields(ReplayRunReport)}
    unknown = set(payload) - expected_fields - {"schema"}
    if unknown:
        raise ContractValidationError(f"report payload has unknown field(s) {sorted(unknown)}")
    body = {k: v for k, v in payload.items() if k != "report_hash"}
    reported_hash = payload.get("report_hash")
    if not isinstance(reported_hash, str) or content_hash(body) != reported_hash:
        raise ContractValidationError("report_hash does not verify against the payload")
    return ReplayRunReport(
        replay_id=str(payload["replay_id"]),
        package_id=str(payload["package_id"]),
        case_set_hash=str(payload["case_set_hash"]),
        baseline=_side_from_payload(payload["baseline"]),  # type: ignore[arg-type]
        candidate=_side_from_payload(payload["candidate"]),  # type: ignore[arg-type]
        baseline_decisions=_decisions_from_payload(payload["baseline_decisions"]),
        candidate_decisions=_decisions_from_payload(payload["candidate_decisions"]),
        diffs=_diffs_from_payload(payload["diffs"]),
        report_hash=reported_hash,
    )


def _decisions_from_payload(raw: object) -> tuple[ReplayCaseDecisions, ...]:
    if not isinstance(raw, (list, tuple)):
        raise ContractValidationError("decisions payload must be a list")
    runs = []
    for run in raw:
        if not isinstance(run, Mapping):
            raise ContractValidationError("each decisions entry must be a mapping")
        decisions = tuple(
            ReplayRuleDecision(
                rule_id=str(d["rule_id"]),
                outcome=str(d["outcome"]),
                summary=str(d["summary"]),
            )
            for d in run["decisions"]  # type: ignore[index]
            if isinstance(d, Mapping)
        )
        runs.append(ReplayCaseDecisions(case_id=str(run["case_id"]), decisions=decisions))
    return tuple(runs)


def _diffs_from_payload(raw: object) -> tuple[ReplayCaseDiff, ...]:
    if not isinstance(raw, (list, tuple)):
        raise ContractValidationError("diffs payload must be a list")
    diffs = []
    for d in raw:
        if not isinstance(d, Mapping):
            raise ContractValidationError("each diff entry must be a mapping")
        diffs.append(
            ReplayCaseDiff(
                case_id=str(d["case_id"]),
                rule_id=str(d["rule_id"]),
                kind=ReplayDiffKind(str(d["kind"])),
                baseline_outcome=(
                    str(d["baseline_outcome"]) if d.get("baseline_outcome") is not None else None
                ),
                candidate_outcome=(
                    str(d["candidate_outcome"]) if d.get("candidate_outcome") is not None else None
                ),
            )
        )
    return tuple(diffs)
