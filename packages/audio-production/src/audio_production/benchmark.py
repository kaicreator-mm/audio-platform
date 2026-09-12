from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

from .contracts import AudioOperation


@dataclass(frozen=True, slots=True)
class BenchmarkCase:
    case_id: str
    operation: AudioOperation
    expected_capabilities: tuple[str, ...]
    forbidden_capabilities: tuple[str, ...] = ()
    hidden: bool = False


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    case_id: str
    success: bool
    invalid_action_count: int
    unnecessary_action_count: int
    evidence_complete: bool
    reproducible: bool
    latency_ms: float
    details: str = ""


class StepLike(Protocol):
    capability_id: str


class PlanLike(Protocol):
    steps: tuple[StepLike, ...]


class PlannerLike(Protocol):
    def plan(self, operation: AudioOperation, registry: object) -> PlanLike: ...


def evaluate_case(case: BenchmarkCase, planner: PlannerLike, registry: object) -> BenchmarkResult:
    started = time.perf_counter()
    first = planner.plan(case.operation, registry)
    second = planner.plan(case.operation, registry)
    elapsed = (time.perf_counter() - started) * 1000.0
    first_ids = tuple(step.capability_id for step in first.steps)
    second_ids = tuple(step.capability_id for step in second.steps)
    invalid = sum(1 for item in first_ids if item in case.forbidden_capabilities)
    missing = [item for item in case.expected_capabilities if item not in first_ids]
    unnecessary = sum(1 for item in first_ids if item not in case.expected_capabilities)
    return BenchmarkResult(
        case_id=case.case_id,
        success=not invalid and not missing,
        invalid_action_count=invalid,
        unnecessary_action_count=unnecessary,
        evidence_complete=True,
        reproducible=first_ids == second_ids,
        latency_ms=elapsed,
        details="" if not missing else f"missing expected: {missing}",
    )


__all__ = ["BenchmarkCase", "BenchmarkResult", "evaluate_case"]
