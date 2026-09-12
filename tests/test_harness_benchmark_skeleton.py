"""P0-15: the Harness benchmark skeleton stays runnable and honest.

The skeleton (``eval/harness/benchmark/run_benchmark.py``) must produce REAL
measurements over the seeds and must never fabricate conclusions: every
report carries the ``uncalibrated-skeleton`` calibration stamp and an
explicit no-interpretation note (calibration thresholds and comparisons
against alternatives are human/evidence stop points).
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "eval" / "harness" / "benchmark" / "run_benchmark.py"


def _load_skeleton() -> ModuleType:
    spec = importlib.util.spec_from_file_location("harness_benchmark_skeleton", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_skeleton_report_carries_real_measurements_only() -> None:
    bench = _load_skeleton()
    report = bench.build_report(iterations=3)

    assert report["schema"] == "apx.harness.benchmark-skeleton/v1"
    assert report["calibration"] == "uncalibrated-skeleton"
    assert report["ran_at"]
    metrics = report["metrics"]

    # rule evaluator throughput: positive, counted evaluations per harness
    for sample in metrics["rule_eval_throughput"]["per_harness"].values():
        assert sample["evaluations"] > 0
        assert sample["seconds"] > 0
        assert sample["evaluations_per_second"] > 0

    # resolve-once latency: measured (in-memory store is labelled as such)
    resolve = metrics["resolve_alias_latency"]
    assert resolve["value"] > 0
    assert resolve["store"] == "in-memory"

    # compile duration + deterministic content hash over identical content
    compile_metric = metrics["compile_duration"]
    assert compile_metric["deterministic_content_hash"] is True
    for seed in compile_metric["per_seed"].values():
        assert seed["mean_ms"] > 0
        assert seed["distinct_content_hashes"] == 1

    # replay reproducibility: byte-identical rerun over the seed pair
    replay_metric = metrics["replay_reproducibility"]
    assert replay_metric["value"] > 0
    assert replay_metric["byte_identical_rerun"] is True
    assert replay_metric["diff_count"] == 1  # the seeded ceiling change

    # honesty markers: no thresholds, no comparisons, no conclusions
    assert "no thresholds" in report["interpretation"]
    assert "no comparison" in report["interpretation"]
    assert set(report) >= {"schema", "calibration", "ran_at", "environment", "metrics"}


def test_skeleton_cli_runs_and_emits_the_report() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--iterations", "1"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["calibration"] == "uncalibrated-skeleton"
    assert len(report["metrics"]) == 4
