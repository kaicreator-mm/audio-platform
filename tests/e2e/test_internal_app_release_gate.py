"""Pytest wrapper for the full internal app release gate.

The gate itself is a standalone script so it can be run from CI or local
shells without pytest overhead; this wrapper simply records its outcome in the
standard test suite and fails with actionable diagnostics.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GATE_SCRIPT = ROOT / "scripts" / "internal_app_release_gate.py"
WEB_DIST_DIR = ROOT / "apps" / "ops-web" / "dist"


@pytest.mark.e2e
@pytest.mark.slow
@pytest.mark.skipif(not WEB_DIST_DIR.is_dir(), reason="ops-web dist not built")
def test_internal_app_release_gate() -> None:
    cmd = [
        sys.executable,
        str(GATE_SCRIPT),
        "--web-dist-dir",
        str(WEB_DIST_DIR),
        "--json",
    ]
    completed = subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )

    if completed.returncode != 0:
        try:
            summary = json.loads(completed.stdout.splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            summary = {"raw_stdout": completed.stdout, "raw_stderr": completed.stderr}
        failed = [
            name for name, status in summary.get("scenarios", {}).items() if status == "failed"
        ]
        errors = summary.get("errors", {})
        message = f"release gate failed scenarios: {failed}\n"
        for name in failed:
            message += f"  {name}: {errors.get(name, 'no error details')}\n"
        pytest.fail(message)

    summary = json.loads(completed.stdout.splitlines()[-1])
    configured = [
        name for name, status in summary.get("scenarios", {}).items() if status != "not_configured"
    ]
    assert summary["failed"] == 0, summary
    assert summary["passed"] == len(configured), summary
