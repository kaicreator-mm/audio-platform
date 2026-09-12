from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from audio_platform_cli.main import cmd_eval_report
from eval_harness import (
    DatasetManifest,
    EvalRun,
    EvalSpec,
    ManifestEntry,
    Rating,
    load_protocol,
    specs,
    write_manifest,
    write_run,
)

ROOT = Path(__file__).resolve().parents[1]


def test_phase2_status_is_explicit_about_blocked_production_work() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "audio_platform_cli.main", "phase2-status"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )

    assert result.returncode == 0, result.stderr
    assert "persistence foundation : READY" in result.stdout
    assert "accounts/tenancy/quotas : READY locally; production BLOCKED" in result.stdout
    assert "MIR/model promotion     : BLOCKED" in result.stdout


def test_specs_command_reports_metric_owned_requirements() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "audio_platform_cli.main", "specs"],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )

    assert result.returncode == 0, result.stderr
    assert "ranking   : actionability" in result.stdout
    assert specs.DIAGNOSIS_USEFULNESS.spec_hash in result.stdout
    assert "PENDING HUMAN REVIEW" in result.stdout
    assert "coverage >=95%" in result.stdout
    assert "raters/item >=3" in result.stdout
    assert "disagreement <=1.20" in result.stdout
    assert "domain [1.0, 5.0]" in result.stdout
    assert "boundary_mae_ms" in result.stdout
    assert "unit_coverage" in result.stdout
    assert "tone_error_rate" in result.stdout


def _diagnosis_run(
    tmp_path: Path,
    *,
    complete: bool,
    spec: EvalSpec = specs.DIAGNOSIS_USEFULNESS,
) -> tuple[Path, Path]:
    manifest = DatasetManifest(
        name="diagnosis-fixture",
        version="v1",
        entries=tuple(
            ManifestEntry(
                item_id=f"item-{i:02d}",
                audio_hash=f"audio-{i:02d}",
                storage_ref=f"fixture/{i:02d}.wav",
            )
            for i in range(10)
        ),
    )
    ratings = [
        Rating(item_id=entry.item_id, rater_id=f"rater-{rater}", metric="actionability", score=4.5)
        for entry in manifest.entries
        for rater in range(3 if complete or entry.item_id != "item-09" else 1)
    ]
    run = EvalRun(
        spec=spec,
        candidate="fixture-candidate",
        manifest=manifest,
        run_id="fixture-run",
        ratings=ratings,
    )
    manifest_path = tmp_path / "manifest.jsonl"
    run_path = tmp_path / "run.jsonl"
    write_manifest(manifest, manifest_path)
    write_run(run, run_path)
    return manifest_path, run_path


def test_eval_report_passes_and_prints_coverage(tmp_path: Path, monkeypatch, capsys) -> None:
    spec = replace(
        specs.DIAGNOSIS_USEFULNESS,
        protocol=load_protocol("tests/fixtures/eval-protocol-v1.json", root=ROOT),
    )
    manifest_path, run_path = _diagnosis_run(tmp_path, complete=True, spec=spec)
    monkeypatch.setattr(specs, "for_id", lambda spec_id: spec if spec_id == spec.id else None)
    exit_code = cmd_eval_report(
        argparse.Namespace(spec=spec.id, manifest=manifest_path, results=run_path)
    )
    output = capsys.readouterr().out

    assert exit_code == 0
    assert f"spec hash: {spec.spec_hash}" in output
    assert "metric   : actionability PASS" in output
    assert "observed=10/10" in output
    assert "coverage=10/10" in output
    assert "gate     : PASS" in output


def test_eval_report_returns_one_for_incomplete_run(tmp_path: Path) -> None:
    manifest_path, run_path = _diagnosis_run(tmp_path, complete=False)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "audio_platform_cli.main",
            "eval-report",
            "--spec",
            specs.DIAGNOSIS_USEFULNESS.id,
            "--manifest",
            str(manifest_path),
            "--results",
            str(run_path),
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )

    assert result.returncode == 1
    assert "pending: actionability item=item-09 observed=1 required=3" in result.stdout
    assert "gate     : FAIL" in result.stdout
