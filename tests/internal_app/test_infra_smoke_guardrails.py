from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "internal_app_infra_smoke",
    Path(__file__).resolve().parents[2] / "scripts/internal_app_infra_smoke.py",
)
assert _SPEC is not None and _SPEC.loader is not None
infra_smoke = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = infra_smoke
_SPEC.loader.exec_module(infra_smoke)

EXPECTATIONS = infra_smoke.EXPECTATIONS
NETWORK = infra_smoke.NETWORK
InfraSmokeError = infra_smoke.InfraSmokeError
run_smoke = infra_smoke.run_smoke


def _completed(stdout: str, returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], returncode, stdout, "")


def _ps_rows() -> str:
    rows = []
    for expectation in EXPECTATIONS:
        labels = ",".join(
            (
                "com.docker.compose.project=v2",
                f"com.docker.compose.service={expectation.service}",
                f"com.docker.compose.config-hash={expectation.config_hash}",
                f"com.docker.compose.image={expectation.image_digest}",
            )
        )
        rows.append(
            json.dumps(
                {
                    "Name": expectation.container,
                    "Project": "v2",
                    "Service": expectation.service,
                    "Image": expectation.image,
                    "State": "running",
                    "Labels": labels,
                    "Networks": NETWORK,
                    "Ports": ", ".join(
                        f"0.0.0.0:{port}->{port}/tcp" for port in expectation.target_ports
                    ),
                }
            )
        )
    return "\n".join(rows)


def _inspect_rows() -> str:
    return "\n".join(
        f"/{expectation.container}|{expectation.image}|{expectation.image_digest}"
        for expectation in EXPECTATIONS
    )


def test_smoke_uses_only_read_only_allowlisted_commands(tmp_path: Path) -> None:
    compose = tmp_path / "docker-compose.yml"
    compose.write_text("services: {}\n", encoding="utf-8")
    expected_hash = hashlib.sha256(compose.read_bytes()).hexdigest()
    calls: list[tuple[str, ...]] = []

    def runner(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        calls.append(tuple(args))
        if args[-2:] == ("config", "--services"):
            return _completed("postgres\nredis\nseaweedfs\n")
        if args[-3:] == ("ps", "--format", "json"):
            return _completed(_ps_rows())
        if args[:2] == ("docker", "inspect"):
            return _completed(_inspect_rows())
        raise AssertionError(f"unexpected command: {args}")

    result = run_smoke(
        compose_file=compose,
        expected_compose_sha256=expected_hash,
        runner=runner,
        enforce_external_path=False,
    )

    assert result["project"] == "v2"
    assert result["network"] == NETWORK
    assert len(result["containers"]) == 3
    assert all(
        not any(token in call for token in ("up", "down", "start", "stop", "restart", "rm"))
        for call in calls
    )


def test_smoke_rejects_project_drift(tmp_path: Path) -> None:
    compose = tmp_path / "docker-compose.yml"
    compose.write_text("services: {}\n", encoding="utf-8")
    with pytest.raises(InfraSmokeError, match="project"):
        run_smoke(
            compose_file=compose,
            project="other",
            expected_compose_sha256=hashlib.sha256(compose.read_bytes()).hexdigest(),
            enforce_external_path=False,
        )
