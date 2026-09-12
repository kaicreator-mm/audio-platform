"""Read-only conformance smoke check for the external internal-app runtime.

The internal application does not own the Docker project that supplies
PostgreSQL, Redis, or SeaweedFS.  This command therefore executes only the
approved inspection commands from HCD-08 and fails closed when the project,
service, container, image, network, port, or compose fingerprint is not the
accepted value.  It never reads the sibling ``.env`` file and never invokes a
Compose lifecycle operation.

The small ``run_smoke`` function is injectable so tests can exercise all
guardrails without a Docker daemon.  The CLI output contains only the
non-secret allowlist and observed fingerprints.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_COMPOSE_FILE = Path("D:/Data/Docker/citylink/v2/docker-compose.yml")
DEFAULT_PROJECT = "v2"
EXPECTED_COMPOSE_SHA256 = "594ab430bc79a9578c1fb7506ef0d1fd6e6bd560001695d0244513067557aa42"
NETWORK = "v2_app_network"


@dataclass(frozen=True, slots=True)
class ServiceExpectation:
    service: str
    container: str
    image: str
    image_digest: str
    config_hash: str
    target_ports: tuple[int, ...]


EXPECTATIONS: tuple[ServiceExpectation, ...] = (
    ServiceExpectation(
        "postgres",
        "my_pg_all",
        "pg18-global:latest",
        "sha256:73b16f092205e4e0f3531a82de0c82ce65f00e757bffb8caec36cd97e0e0a8d3",
        "3957238db5ff612f9b3c2d57376c8c4272824c02de6e4c3570283724bb757841",
        (5432,),
    ),
    ServiceExpectation(
        "redis",
        "my_redis_v2",
        "redis:latest",
        "sha256:63e868dc880e93d92619b88395d578ea5ab37f15f873ecf4dc58aac7666582c8",
        "d7d60822879ff04958e856e351c091ea04b73366adba3105e78426369b595109",
        (6379,),
    ),
    ServiceExpectation(
        "seaweedfs",
        "my_seaweedfs",
        "chrislusf/seaweedfs:latest",
        "sha256:ffe7f982d7ef98c5aeb36de4325242c523b6297b44befdb3677d71b20688a872",
        "5339c057cd4334ee07a4aabba7ebb7e2110888cea7099768f47dc25d904edb03",
        (8080, 8333, 8888, 9333),
    ),
)


class InfraSmokeError(RuntimeError):
    """The external runtime did not satisfy the accepted read-only contract."""


Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def run_smoke(
    *,
    compose_file: Path = DEFAULT_COMPOSE_FILE,
    project: str = DEFAULT_PROJECT,
    expected_compose_sha256: str = EXPECTED_COMPOSE_SHA256,
    runner: Runner | None = None,
    enforce_external_path: bool = True,
) -> dict[str, Any]:
    """Inspect and validate the accepted external Compose project.

    ``runner`` is intended for unit tests.  A production invocation always
    uses ``subprocess.run`` with an argument list (never a shell), a bounded
    timeout, and ``check=False`` so failures are converted to a safe error.
    """

    if project != DEFAULT_PROJECT:
        raise InfraSmokeError(f"compose project must be {DEFAULT_PROJECT!r}")
    compose_path = compose_file.expanduser()
    if enforce_external_path and compose_path != DEFAULT_COMPOSE_FILE:
        raise InfraSmokeError("compose file is outside the accepted external runtime")
    if not compose_path.is_file():
        raise InfraSmokeError(f"accepted compose file is missing: {compose_path}")
    observed_hash = hashlib.sha256(compose_path.read_bytes()).hexdigest()
    if observed_hash != expected_compose_sha256:
        raise InfraSmokeError("accepted compose fingerprint is stale")

    execute = runner or _subprocess_runner
    prefix = ("docker", "compose", "-f", str(compose_path), "-p", project)
    services = _run_json_lines(execute((*prefix, "config", "--services")), "compose services")
    observed_services = tuple(
        line.strip() for line in services if isinstance(line, str) and line.strip()
    )
    expected_services = tuple(expectation.service for expectation in EXPECTATIONS)
    if set(observed_services) != set(expected_services):
        raise InfraSmokeError("compose service set is outside the accepted allowlist")

    rows = _run_json_lines(execute((*prefix, "ps", "--format", "json")), "compose ps")
    by_service: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise InfraSmokeError("compose ps returned a non-object row")
        service = row.get("Service")
        if not isinstance(service, str) or service in by_service:
            raise InfraSmokeError("compose ps has a duplicate or invalid service")
        by_service[service] = row
    if set(by_service) != set(expected_services):
        raise InfraSmokeError("running service set is outside the accepted allowlist")

    inspect_args = (
        "docker",
        "inspect",
        "--format",
        "{{.Name}}|{{.Config.Image}}|{{.Image}}",
        *(expectation.container for expectation in EXPECTATIONS),
    )
    inspect = execute(inspect_args)
    _require_success(inspect, "docker inspect")
    inspected = _parse_inspect(inspect.stdout)

    containers: list[dict[str, Any]] = []
    for expectation in EXPECTATIONS:
        row = by_service[expectation.service]
        _validate_ps_row(row, expectation, project)
        name, image, digest = inspected.get(expectation.container, (None, None, None))
        if name != f"/{expectation.container}" or image != expectation.image:
            raise InfraSmokeError(f"container image mismatch for {expectation.service}")
        if digest != expectation.image_digest:
            raise InfraSmokeError(f"container image digest mismatch for {expectation.service}")
        containers.append(
            {
                "service": expectation.service,
                "container": expectation.container,
                "image": expectation.image,
                "image_digest": digest,
                "compose_config_hash": expectation.config_hash,
                "ports": list(expectation.target_ports),
                "state": "running",
                "network": NETWORK,
            }
        )

    return {
        "schema": "audio-platform.internal-app-infra-smoke/v1",
        "project": project,
        "compose_file": str(compose_path),
        "compose_sha256": observed_hash,
        "network": NETWORK,
        "services": list(expected_services),
        "containers": containers,
        "observed_at": datetime.now(UTC).isoformat(),
    }


def _subprocess_runner(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(args),
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise InfraSmokeError(f"inspection command failed: {exc.__class__.__name__}") from exc


def _run_json_lines(result: subprocess.CompletedProcess[str], label: str) -> list[Any]:
    _require_success(result, label)
    values: list[Any] = []
    for line in result.stdout.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            values.append(json.loads(stripped))
        except json.JSONDecodeError:
            values.append(stripped)
    return values


def _require_success(result: subprocess.CompletedProcess[str], label: str) -> None:
    if result.returncode != 0:
        raise InfraSmokeError(f"{label} exited with {result.returncode}")


def _parse_inspect(output: str) -> dict[str, tuple[str, str, str]]:
    values: dict[str, tuple[str, str, str]] = {}
    for line in output.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            raise InfraSmokeError("docker inspect output is malformed")
        name, image, digest = parts
        if not name or not image or not digest:
            raise InfraSmokeError("docker inspect output is incomplete")
        container = name.removeprefix("/")
        if container in values:
            raise InfraSmokeError("docker inspect returned duplicate containers")
        values[container] = (name, image, digest)
    if set(values) != {expectation.container for expectation in EXPECTATIONS}:
        raise InfraSmokeError("docker inspect returned an unexpected container set")
    return values


def _validate_ps_row(row: Mapping[str, Any], expectation: ServiceExpectation, project: str) -> None:
    if row.get("Name") != expectation.container or row.get("Project") != project:
        raise InfraSmokeError(f"project/container mismatch for {expectation.service}")
    if row.get("Image") != expectation.image or row.get("State") != "running":
        raise InfraSmokeError(f"image/state mismatch for {expectation.service}")
    labels = _labels(row.get("Labels"))
    if labels.get("com.docker.compose.project") != project:
        raise InfraSmokeError(f"project label mismatch for {expectation.service}")
    if labels.get("com.docker.compose.service") != expectation.service:
        raise InfraSmokeError(f"service label mismatch for {expectation.service}")
    if labels.get("com.docker.compose.config-hash") != expectation.config_hash:
        raise InfraSmokeError(f"compose config hash mismatch for {expectation.service}")
    if labels.get("com.docker.compose.image") != expectation.image_digest:
        raise InfraSmokeError(f"compose image label mismatch for {expectation.service}")
    networks = {value.strip() for value in str(row.get("Networks", "")).split(",") if value.strip()}
    if NETWORK not in networks:
        raise InfraSmokeError(f"network mismatch for {expectation.service}")
    ports = {int(target) for target in re.findall(r"->(\d+)/tcp", str(row.get("Ports", "")))}
    if ports != set(expectation.target_ports):
        raise InfraSmokeError(f"published port set mismatch for {expectation.service}")


def _labels(value: object) -> dict[str, str]:
    if not isinstance(value, str):
        raise InfraSmokeError("compose labels are missing")
    labels: dict[str, str] = {}
    for item in value.split(","):
        key, separator, label_value = item.partition("=")
        if separator:
            labels[key] = label_value
    return labels


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-file", type=Path, default=DEFAULT_COMPOSE_FILE)
    parser.add_argument("--project", default=DEFAULT_PROJECT)
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    try:
        result = run_smoke(compose_file=args.compose_file, project=args.project)
    except InfraSmokeError as exc:
        print(f"infra smoke failed: {exc}")
        return 1
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print(
            f"infra smoke passed: project={result['project']} "
            f"compose_sha256={result['compose_sha256']} services={','.join(result['services'])}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
