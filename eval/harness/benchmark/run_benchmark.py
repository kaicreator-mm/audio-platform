"""Harness benchmark SKELETON (v1.5 P0-15) -- raw measurements only.

This script defines the v1.5 Harness benchmark metric framework and report
format, and runs each metric against the committed seed harnesses to produce
REAL measurements. It is deliberately conclusion-free:

* no comparison against any alternative approach (the "Harness benefit"
  comparison belongs to the P1-11 professional-harness benchmark gate, and
  no calibrated baseline exists yet);
* no pass/fail thresholds -- calibration thresholds are a human/evidence
  stop point and are NOT invented here;
* every report is stamped ``"calibration": "uncalibrated-skeleton"``.

Metric framework (P0 release-gate adjacent, all measured on the seeds):

1. ``rule_eval_throughput``   P0-06 deterministic evaluator, evaluations/s,
   over both seed rule sets driven by the committed replay-case inputs plus
   two synthetic contexts (healthy / clipping).
2. ``resolve_alias_latency``  P0-05 resolve-once, ms/resolve, including the
   unit-of-work open, against the in-memory registry (no store I/O -- the
   measurement is labelled as such; a PostgreSQL-profile variant is future
   calibration work, not invented numbers).
3. ``compile_duration``       P0-04 compiler, ms/compile per seed, plus a
   deterministic content-hash check (compile twice, hashes must match).
4. ``replay_reproducibility`` P0-14 replay over a registered seed pair
   (baseline -1.0 dBTP vs candidate -2.0 dBTP ceiling): duration ms and the
   byte-identical-rerun flag.

Report format: one JSON document (schema ``apx.harness.benchmark-skeleton/v1``)
printed to stdout, or written to ``--output``. Wall-clock timing uses
``time.perf_counter``; run timestamps use UTC wall time. Nothing here is a
benchmark CONCLUSION -- the report carries measurements and labels only.

Usage::

    uv run python eval/harness/benchmark/run_benchmark.py [--iterations 200]
    uv run python eval/harness/benchmark/run_benchmark.py \
        --output eval/harness/reports/benchmark-skeleton.json
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from audio_harness import compiler as hcomp
from audio_harness import contracts as hc
from audio_harness import replay as hreplay
from audio_harness import rules_eval
from audio_harness.aliasing import HarnessPin, resolve_alias
from audio_harness.contracts.vocabularies import AliasKind
from audio_harness.persistence import InMemoryHarnessRegistry
from audio_harness.seeds import delivery_qc as dq
from audio_harness.seeds import source_inspection as si

ROOT = Path(__file__).resolve().parents[3]
REPLAY_CASES = ROOT / "eval" / "harness" / "cases" / "audio-source-inspection-seed.json"

BENCHMARK_SCHEMA = "apx.harness.benchmark-skeleton/v1"
CALIBRATION_LABEL = "uncalibrated-skeleton"

T0 = "2026-09-12T08:00:00+00:00"
T1 = "2026-09-12T11:00:00+00:00"
CANDIDATE_SNAPSHOT_ID = "snapshot.audio.source-inspection-1.1.0-bench"
REPLAY_ID = "replay.benchmark.audio-source-inspection"


# ------------------------------------------------------------------ helpers


def _evaluation_contexts() -> list[tuple[str, dict[str, Any]]]:
    """The committed replay cases plus two synthetic contexts (named)."""
    cases = json.loads(REPLAY_CASES.read_text(encoding="utf-8"))["cases"]
    contexts = [(case["case_id"], dict(case["inputs"])) for case in cases]
    contexts.append(
        (
            "bench.synthetic.healthy-studio",
            {
                "measurements": {
                    "true_peak_dbtp": -6.0,
                    "loudness_lufs": -18.0,
                    "sample_rate_hz": 48000,
                },
                "media": {"codec": "wav"},
            },
        )
    )
    contexts.append(
        (
            "bench.synthetic.clipping-master",
            {
                "measurements": {
                    "true_peak_dbtp": 0.0,
                    "loudness_lufs": -9.5,
                    "sample_rate_hz": 48000,
                },
                "media": {"codec": "mp3"},
            },
        )
    )
    return contexts


def _candidate_rules(threshold: float = -2.0) -> tuple[hc.Rule, ...]:
    """The source-inspection seed rules with a stricter true-peak ceiling."""
    modified = []
    for rule in si.build_source_inspection_seed().rules:
        if rule.rule_id.endswith("true-peak-ceiling"):
            rule = dataclasses.replace(
                rule, condition={"<=": [{"var": "measurements.true_peak_dbtp"}, threshold]}
            )
        modified.append(rule)
    return tuple(modified)


def _register_benchmark_pair(registry: InMemoryHarnessRegistry) -> tuple[HarnessPin, HarnessPin]:
    """Register the seed (baseline) plus a stricter follow-up compilation
    (candidate) and return one pin per side."""
    seed = si.build_source_inspection_seed()
    si.register_source_inspection(
        registry, snapshot_id="snapshot.audio.source-inspection-1.0.0-bench"
    )

    candidate_version = dataclasses.replace(
        seed.version, version="1.1.0", created_at=T1, created_by="benchmark:p0-15"
    )
    candidate = hcomp.compile_snapshot(
        {
            seed.package.package_id: hcomp.PackageAuthoring(
                package=seed.package,
                version=candidate_version,
                primitives=seed.primitives,
                rules=_candidate_rules(),
                required_tools=seed.required_tools,
            )
        },
        seed.package.package_id,
        snapshot_id=CANDIDATE_SNAPSHOT_ID,
        compiled_at=T1,
        tool_catalog=si.SOURCE_INSPECTION_TOOL_CATALOG,
    )
    with registry.unit_of_work() as uow:
        uow.versions.add(candidate_version)
        uow.snapshots.add(candidate)
        uow.commit()
        baseline_pin = resolve_alias(
            uow, package_id=si.SEED_PACKAGE_ID, alias=AliasKind.ACTIVE, at=T1
        )
        assert candidate.content_hash is not None
        candidate_pin = HarnessPin(
            package_id=candidate.package_id,
            alias=AliasKind.ACTIVE,
            alias_revision=baseline_pin.alias_revision + 1,
            version_id=candidate.version_id,
            snapshot_id=CANDIDATE_SNAPSHOT_ID,
            content_hash=candidate.content_hash,
            execution_mode=candidate_version.execution_mode,
            risk_level=candidate_version.risk_level,
            resolved_at=T1,
        )
    return baseline_pin, candidate_pin


# ------------------------------------------------------------------- metrics


def measure_rule_eval_throughput(iterations: int) -> dict[str, Any]:
    """Metric 1: P0-06 evaluator throughput (evaluations/second)."""
    si_seed = si.build_source_inspection_seed()
    dq_seed = dq.build_delivery_qc_seed()
    contexts = _evaluation_contexts()
    samples: dict[str, Any] = {}
    for name, rules in (
        ("audio.source-inspection", si_seed.rules),
        ("audio.delivery-qc", dq_seed.rules),
    ):
        started = time.perf_counter()
        evaluations = 0
        for _ in range(iterations):
            for rule in rules:
                for _name, inputs in contexts:
                    rules_eval.evaluate_rule(rule, inputs)
                    evaluations += 1
        seconds = time.perf_counter() - started
        samples[name] = {
            "rules": len(rules),
            "contexts": len(contexts),
            "evaluations": evaluations,
            "seconds": round(seconds, 6),
            "evaluations_per_second": round(evaluations / seconds, 1) if seconds else None,
        }
    return {
        "unit": "evaluations/second",
        "per_harness": samples,
        "notes": (
            "P0-06 deterministic evaluator over the seed rule sets; contexts "
            "are the committed replay cases plus two synthetic ones; "
            "single-process warm-interpreter wall-clock, no store I/O"
        ),
    }


def measure_resolve_alias_latency(iterations: int) -> dict[str, Any]:
    """Metric 2: P0-05 resolve-once latency (ms/resolve, in-memory store)."""
    registry = InMemoryHarnessRegistry()
    si.register_source_inspection(registry)
    durations: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter()
        with registry.unit_of_work() as uow:
            resolve_alias(uow, package_id=si.SEED_PACKAGE_ID, alias=AliasKind.ACTIVE, at=T1)
        durations.append((time.perf_counter() - started) * 1000.0)
    return {
        "value": round(statistics.fmean(durations), 6),
        "unit": "milliseconds/resolve",
        "iterations": iterations,
        "min_ms": round(min(durations), 6),
        "max_ms": round(max(durations), 6),
        "store": "in-memory",
        "notes": (
            "includes the unit-of-work open; the in-memory store performs no "
            "SQL -- a durable-store profile is future calibration work"
        ),
    }


def measure_compile_duration(iterations: int) -> dict[str, Any]:
    """Metric 3: P0-04 compiler duration (ms/compile) + hash determinism."""
    results: dict[str, Any] = {"per_seed": {}, "unit": "milliseconds/compile"}
    for name, compile_fn in (
        ("audio.source-inspection", si.compile_source_inspection_snapshot),
        ("audio.delivery-qc", dq.compile_delivery_qc_snapshot),
    ):
        durations: list[float] = []
        hashes: set[str] = set()
        for _ in range(iterations):
            started = time.perf_counter()
            snapshot = compile_fn()
            durations.append((time.perf_counter() - started) * 1000.0)
            hashes.add(snapshot.content_hash or "")
        results["per_seed"][name] = {
            "iterations": iterations,
            "mean_ms": round(statistics.fmean(durations), 6),
            "min_ms": round(min(durations), 6),
            "max_ms": round(max(durations), 6),
            "distinct_content_hashes": len(hashes),
        }
    results["deterministic_content_hash"] = all(
        seed["distinct_content_hashes"] == 1 for seed in results["per_seed"].values()
    )
    results["notes"] = (
        "P0-04 compiler over the seed authoring state; identical content must "
        "compile to an identical content hash (registry identity excluded)"
    )
    return results


def measure_replay_reproducibility(iterations: int) -> dict[str, Any]:
    """Metric 4: P0-14 replay duration + byte-identical rerun over the seeds."""
    registry = InMemoryHarnessRegistry()
    baseline_pin, candidate_pin = _register_benchmark_pair(registry)
    cases = hreplay.load_case_set(
        {
            "schema": hreplay.REPLAY_CASES_SCHEMA,
            "package_id": si.SEED_PACKAGE_ID,
            "cases": json.loads(REPLAY_CASES.read_text(encoding="utf-8"))["cases"],
        }
    )
    spec = hreplay.ReplayRunSpec(
        replay_id=REPLAY_ID,
        package_id=si.SEED_PACKAGE_ID,
        baseline=baseline_pin,
        candidate=candidate_pin,
        cases=cases,
    )
    durations: list[float] = []
    payloads: list[bytes] = []
    diffs: list[int] = []
    for _ in range(max(1, iterations)):
        started = time.perf_counter()
        with registry.unit_of_work() as uow:
            report = hreplay.run_replay(spec, uow)
        durations.append((time.perf_counter() - started) * 1000.0)
        payloads.append(hreplay.canonical_report_bytes(report))
        diffs.append(len(report.diffs))
    return {
        "value": round(statistics.fmean(durations), 6),
        "unit": "milliseconds/replay",
        "iterations": max(1, iterations),
        "cases": len(cases),
        "diff_count": diffs[0],
        "byte_identical_rerun": len(set(payloads)) == 1,
        "notes": (
            "P0-14 replay reuses the production P0-06 evaluator against two "
            "pinned snapshots (baseline -1.0 dBTP vs candidate -2.0 dBTP "
            "ceiling); the report carries no wall-clock, so reruns are "
            "byte-identical by construction -- the metric verifies it"
        ),
    }


# -------------------------------------------------------------------- report


def build_report(*, iterations: int) -> dict[str, Any]:
    """Run every metric once and assemble the canonical report document."""
    ran_at = datetime.now(UTC).isoformat()
    report: dict[str, Any] = {
        "schema": BENCHMARK_SCHEMA,
        "calibration": CALIBRATION_LABEL,
        "ran_at": ran_at,
        "environment": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
        },
        "configuration": {"iterations": iterations},
        "metrics": {
            "rule_eval_throughput": measure_rule_eval_throughput(iterations),
            "resolve_alias_latency": measure_resolve_alias_latency(iterations),
            "compile_duration": measure_compile_duration(iterations),
            "replay_reproducibility": measure_replay_reproducibility(iterations),
        },
        "interpretation": (
            "none: raw measurements only -- no thresholds (uncalibrated), no "
            "comparison against alternative approaches, no win/loss claims"
        ),
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--iterations",
        type=int,
        default=200,
        help="repeat count per timed metric (default 200; use small values for smoke runs)",
    )
    parser.add_argument("--output", type=Path, default=None, help="also write the report here")
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("--iterations must be >= 1")

    report = build_report(iterations=args.iterations)
    rendered = json.dumps(report, indent=2, sort_keys=True)
    print(rendered)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
