from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class EvalRun:
    id: str
    spec_id: str
    spec_hash: str
    candidate: str
    dataset_hash: str
    state: str = "open"
    objectives: tuple[dict[str, object], ...] = ()
    result: dict[str, object] | None = None
    passed: bool | None = None
    created_by: str = ""
    created_at: str = ""
    closed_at: str | None = None

    __tablename__ = "eval_runs"


@dataclass(frozen=True, slots=True)
class EvalObjective:
    run_id: str
    metric_id: str
    required_coverage: int
    required_raters: int
    threshold: dict[str, object] = field(default_factory=dict)

    __tablename__ = "eval_objectives"
