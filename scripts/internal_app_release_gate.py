"""Full internal browser and failure-recovery release gate.

The gate exercises the internal operator console end-to-end against a
repository-owned SQLite/local-storage profile. Scenarios that require
optional external dependencies (Playwright browsers, Redis/RQ) report
``not_configured`` rather than failing, so the gate is always runnable and
clearly distinguishes missing infrastructure from a regression.

Exit codes:
  0  all configured scenarios passed
  1  at least one configured scenario failed
  2  environment/argument error
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"

# Dev token used for the gate. It is never logged or persisted.
GATE_TOKEN = "t" * 32

# Forbidden patterns for the no-secrets scan. These are intentionally broad
# enough to catch bearer tokens, env prefixes, and build-time secret injection.
SECRET_PATTERNS = [
    re.compile(r"bearer\s+[a-zA-Z0-9_\-]{32,}", re.IGNORECASE),
    re.compile(r"AUDIO_PLATFORM_[A-Z_]+\s*="),
    re.compile(r"import\.meta\.env"),
    re.compile(r"VITE_[A-Z_]+"),
]


class GateError(RuntimeError):
    """A release-gate scenario failed with an actionable message."""


class Result:
    """Collect per-scenario pass/fail/not_configured outcomes."""

    def __init__(self) -> None:
        self.scenarios: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.evidence: dict[str, Any] = {}

    def record(
        self,
        name: str,
        status: str,
        *,
        error: str | None = None,
        evidence: Any = None,
    ) -> None:
        self.scenarios[name] = status
        if error is not None:
            self.errors[name] = error
        if evidence is not None:
            self.evidence[name] = evidence

    def exit_code(self) -> int:
        if any(status == "failed" for status in self.scenarios.values()):
            return 1
        return 0

    def summary(self) -> dict[str, Any]:
        return {
            "schema": "audio-platform.internal-app-release-gate/v1",
            "scenarios": dict(self.scenarios),
            "errors": dict(self.errors),
            "evidence": dict(self.evidence),
            "passed": sum(1 for s in self.scenarios.values() if s == "passed"),
            "failed": sum(1 for s in self.scenarios.values() if s == "failed"),
            "not_configured": sum(1 for s in self.scenarios.values() if s == "not_configured"),
        }


class ApiServer:
    """Start and stop the ops API as a real HTTP subprocess."""

    def __init__(
        self,
        *,
        port: int,
        data_dir: Path,
        music_root: Path,
        web_dist_dir: Path | None = None,
        database_url: str | None = None,
    ) -> None:
        self.port = port
        self.data_dir = data_dir
        self.music_root = music_root
        self.web_dist_dir = web_dist_dir
        self.database_url = database_url or f"sqlite:///{data_dir / 'gate.sqlite3'}"
        self.process: subprocess.Popen[Any] | None = None
        self.base_url = f"http://127.0.0.1:{port}"

    def _env(self) -> dict[str, str]:
        env = os.environ.copy()
        env.update(
            {
                "AUDIO_PLATFORM_DATABASE_URL": self.database_url,
                "AUDIO_PLATFORM_DATA_DIR": str(self.data_dir),
                "AUDIO_PLATFORM_MUSIC_ROOT": str(self.music_root),
                "AUDIO_PLATFORM_DEV_TOKEN": GATE_TOKEN,
                "AUDIO_PLATFORM_JOB_MODE": "inline",
                "AUDIO_PLATFORM_ENVIRONMENT": "test",
                "AUDIO_PLATFORM_LOG_LEVEL": "INFO",
                "AUDIO_PLATFORM_PROBE_EXTERNAL_SERVICES": "false",
            }
        )
        if self.web_dist_dir is not None:
            env["AUDIO_PLATFORM_WEB_DIST_DIR"] = str(self.web_dist_dir)
        return env

    def start(self, timeout: float = 30.0) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.music_root.mkdir(parents=True, exist_ok=True)
        self._migrate()
        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "audio_platform_ops_api.app:create_app",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
        ]
        self.process = subprocess.Popen(
            cmd,
            cwd=ROOT,
            env=self._env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                response = urllib.request.urlopen(f"{self.base_url}/api/system/live", timeout=1.0)
                if response.status == 200:
                    return
            except urllib.error.URLError:
                if self.process.poll() is not None:
                    raise GateError(
                        f"API process exited early with code {self.process.returncode}"
                    ) from None
                time.sleep(0.2)
        raise GateError("API server did not become live within timeout")

    def _migrate(self) -> None:
        completed = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", "head"],
            cwd=ROOT,
            env=self._env(),
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            raise GateError(f"alembic migration failed: {completed.stdout} {completed.stderr}")

    def stop(self) -> None:
        if self.process is None:
            return
        try:
            self.process.terminate()
            self.process.wait(timeout=10.0)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5.0)
        finally:
            self.process = None

    def logs(self) -> tuple[str, str]:
        if self.process is None:
            return "", ""
        stdout = self.process.stdout.read() if self.process.stdout else ""
        stderr = self.process.stderr.read() if self.process.stderr else ""
        return stdout, stderr


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _request(
    method: str,
    url: str,
    *,
    token: str | None = None,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    expected: int | tuple[int, ...] = 200,
) -> tuple[int, dict[str, Any]]:
    request_headers = dict(headers or {})
    if token is not None:
        request_headers["Authorization"] = f"Bearer {token}"
    if body is not None and "Content-Type" not in request_headers:
        request_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(req, timeout=30.0) as response:
            payload = response.read()
            data = json.loads(payload.decode("utf-8")) if payload else {}
            status = response.status
    except urllib.error.HTTPError as exc:
        payload = exc.read()
        data = json.loads(payload.decode("utf-8")) if payload else {}
        status = exc.code
    expected_codes = expected if isinstance(expected, tuple) else (expected,)
    if status not in expected_codes:
        raise GateError(f"{method} {url} returned {status}: {data}")
    return status, data


def _build_minimal_wav() -> bytes:
    """Return a tiny 48 kHz mono 16-bit PCM WAV file."""

    sample_rate = 48000
    duration_seconds = 0.1
    num_samples = int(sample_rate * duration_seconds)
    byte_rate = sample_rate * 2  # mono 16-bit
    data_size = num_samples * 2
    header = b"RIFF"
    header += struct.pack("<I", 36 + data_size)
    header += b"WAVE"
    header += b"fmt "
    header += struct.pack("<I", 16)  # fmt chunk size
    header += struct.pack("<H", 1)  # PCM
    header += struct.pack("<H", 1)  # mono
    header += struct.pack("<I", sample_rate)
    header += struct.pack("<I", byte_rate)
    header += struct.pack("<H", 2)  # block align
    header += struct.pack("<H", 16)  # bits per sample
    header += b"data"
    header += struct.pack("<I", data_size)
    return header + b"\x00" * data_size


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _run_script(name: str, *args: str, timeout: float = 120.0) -> tuple[int, str, str]:
    script = ROOT / "scripts" / name
    cmd = [sys.executable, str(script), *args]
    completed = subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    return completed.returncode, completed.stdout, completed.stderr


def _scenario_authenticate(server: ApiServer, result: Result) -> None:
    status, data = _request("GET", f"{server.base_url}/api/songs?limit=1", token=GATE_TOKEN)
    if status == 200 and "items" in data:
        result.record("authenticate", "passed", evidence={"song_count": len(data["items"])})
    else:
        raise GateError(f"authentication probe failed: {data}")


def _scenario_browse_views(server: ApiServer, result: Result) -> None:
    checks: list[dict[str, Any]] = []
    for path, field in (
        ("/api/songs?limit=1", "items"),
        ("/api/jobs?limit=1", "items"),
        ("/api/operators?limit=1", "items"),
        ("/api/system/health", "status"),
    ):
        status, data = _request("GET", f"{server.base_url}{path}", token=GATE_TOKEN)
        if status != 200 or field not in data:
            raise GateError(f"browse probe {path} failed: {data}")
        checks.append({"path": path, "status": status})
    result.record("browse_views", "passed", evidence={"checks": checks})


def _scenario_upload_import(server: ApiServer, result: Result) -> None:
    audio = _build_minimal_wav()
    content_hash = _sha256(audio)
    status, song = _request(
        "POST",
        f"{server.base_url}/api/songs",
        token=GATE_TOKEN,
        body=json.dumps({"title": "Release gate fixture"}).encode("utf-8"),
        headers={"Idempotency-Key": "gate-song-1"},
        expected=201,
    )
    song_id = song["id"]
    status, session = _request(
        "POST",
        f"{server.base_url}/api/assets/upload-sessions",
        token=GATE_TOKEN,
        body=json.dumps(
            {
                "song_id": song_id,
                "filename": "gate.wav",
                "media_type": "audio/wav",
                "size_bytes": len(audio),
                "content_hash": content_hash,
                "multipart": False,
            }
        ).encode("utf-8"),
        headers={"Idempotency-Key": "gate-upload-1"},
        expected=201,
    )
    upload_url = session["requests"][0]["url"]
    upload_token = session["requests"][0]["headers"]["X-Upload-Token"]
    if upload_url.startswith("/"):
        upload_url = f"{server.base_url}{upload_url}"
    _request(
        "PUT",
        upload_url,
        token=GATE_TOKEN,
        body=audio,
        headers={
            "X-Upload-Token": upload_token,
            "Content-Type": "audio/wav",
            "Idempotency-Key": "gate-write-1",
        },
        expected=201,
    )
    status, receipt = _request(
        "POST",
        f"{server.base_url}/api/assets/imports",
        token=GATE_TOKEN,
        body=json.dumps({"upload_id": session["upload_id"], "completed_parts": []}).encode("utf-8"),
        headers={"Idempotency-Key": "gate-import-1"},
        expected=201,
    )
    result.record(
        "upload_import",
        "passed",
        evidence={
            "song_id": song_id,
            "asset_id": receipt["asset"]["id"],
            "version_id": receipt["version"]["id"],
            "content_hash": content_hash,
        },
    )


def _scenario_job_lifecycle(server: ApiServer, result: Result) -> None:
    # Start a metadata-only analysis job against the imported fixture and observe
    # it complete through the inline job dispatcher.
    status, songs = _request("GET", f"{server.base_url}/api/songs?limit=1", token=GATE_TOKEN)
    if not songs["items"]:
        raise GateError("no songs available for job lifecycle scenario")
    song = songs["items"][0]
    song_id = song["id"]
    versions = song.get("versions", [])
    if not versions:
        # Fetch the version graph if the list view does not embed versions.
        status, graph = _request(
            "GET", f"{server.base_url}/api/songs/{song_id}/versions", token=GATE_TOKEN
        )
        nodes = graph.get("nodes", [])
        if not nodes:
            raise GateError("no versions available for job lifecycle scenario")
        input_version_id = nodes[0]["version"]["id"]
    else:
        input_version_id = versions[0]["id"]
    status, receipt = _request(
        "POST",
        f"{server.base_url}/api/analysis",
        token=GATE_TOKEN,
        body=json.dumps(
            {
                "song_id": song_id,
                "input_version_id": input_version_id,
                "analyzer_kind": "media.metadata",
                "parameters": {},
            }
        ).encode("utf-8"),
        headers={"Idempotency-Key": "gate-analysis-1"},
        expected=(200, 201, 202),
    )
    job_id = receipt.get("job_id") or receipt.get("id")
    if not job_id:
        raise GateError(f"analysis receipt has no job id: {receipt}")
    deadline = time.monotonic() + 30.0
    final_state = "created"
    while time.monotonic() < deadline:
        status, job = _request("GET", f"{server.base_url}/api/jobs/{job_id}", token=GATE_TOKEN)
        final_state = job["state"]
        if final_state in {"succeeded", "failed"}:
            break
        time.sleep(0.3)
    if final_state != "succeeded":
        raise GateError(f"analysis job ended in state {final_state}")
    result.record(
        "job_lifecycle",
        "passed",
        evidence={"job_id": job_id, "final_state": final_state},
    )


def _scenario_session_reset(server: ApiServer, result: Result) -> None:
    # Direct API evidence that an invalid token is rejected everywhere.
    status, _ = _request(
        "GET",
        f"{server.base_url}/api/songs?limit=1",
        token="invalid-token-that-is-not-32-bytes",
        expected=401,
    )
    result.record("session_reset", "passed", evidence={"invalid_token_rejected": status == 401})


def _scenario_schema_signature(server: ApiServer, result: Result) -> None:
    if server.database_url.startswith("sqlite:"):
        result.record(
            "schema_signature",
            "not_configured",
            error=(
                "schema signature runs against PostgreSQL; SQLite reflection is not authoritative"
            ),
        )
        return
    code, stdout, stderr = _run_script(
        "check_internal_app_schema.py",
        "--url",
        server.database_url,
    )
    if code == 0:
        result.record("schema_signature", "passed", evidence={"output": stdout.strip()})
    else:
        raise GateError(f"schema signature failed: {stdout} {stderr}")


def _scenario_backup_restore(result: Result) -> None:
    code, stdout, stderr = _run_script("internal_app_backup_restore_drill.py", "--json")
    if code == 0:
        data = json.loads(stdout)
        result.record("backup_restore", "passed", evidence=data)
    else:
        raise GateError(f"backup/restore drill failed: {stdout} {stderr}")


def _scenario_rollback_rehearsal(result: Result) -> None:
    code, stdout, stderr = _run_script("rehearse_internal_app_rollback.py", "--json")
    if code == 0:
        data = json.loads(stdout)
        result.record("rollback_rehearsal", "passed", evidence=data)
    else:
        raise GateError(f"rollback rehearsal failed: {stdout} {stderr}")


def _scenario_no_secrets_in_dist(web_dist_dir: Path | None, result: Result) -> None:
    if web_dist_dir is None or not web_dist_dir.is_dir():
        result.record(
            "no_secrets_in_dist",
            "not_configured",
            error="web dist dir is not configured; build the ops-web app to scan bundles",
        )
        return
    hits: list[dict[str, str]] = []
    for path in web_dist_dir.rglob("*"):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except (OSError, UnicodeDecodeError):
            continue
        for pattern in SECRET_PATTERNS:
            for match in pattern.finditer(text):
                hits.append(
                    {
                        "file": path.relative_to(web_dist_dir).as_posix(),
                        "pattern": pattern.pattern[:40],
                        "snippet": text[max(0, match.start() - 20) : match.end() + 20],
                    }
                )
    if hits:
        raise GateError(f"found {len(hits)} potential secret leaks in dist")
    scanned = len(list(web_dist_dir.rglob("*")))
    result.record("no_secrets_in_dist", "passed", evidence={"scanned_files": scanned})


def _scenario_no_secrets_in_logs(log_dir: Path | None, result: Result) -> None:
    if log_dir is None or not log_dir.is_dir():
        result.record(
            "no_secrets_in_logs",
            "not_configured",
            error="no log directory configured for scan",
        )
        return
    hits: list[dict[str, str]] = []
    for path in log_dir.rglob("*.log"):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except (OSError, UnicodeDecodeError):
            continue
        for pattern in SECRET_PATTERNS:
            for match in pattern.finditer(text):
                hits.append(
                    {
                        "file": path.relative_to(log_dir).as_posix(),
                        "pattern": pattern.pattern[:40],
                        "snippet": text[max(0, match.start() - 20) : match.end() + 20],
                    }
                )
    if hits:
        raise GateError(f"found {len(hits)} potential secret leaks in logs")
    scanned = len(list(log_dir.rglob("*.log")))
    result.record("no_secrets_in_logs", "passed", evidence={"scanned_files": scanned})


def _run_browser_scenarios(base_url: str, result: Result) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        for name in ("browser_authentication", "browser_browse_views", "browser_session_reset"):
            result.record(
                name,
                "not_configured",
                error=f"Python Playwright is not installed: {exc}",
            )
        return

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        try:
            auth_ok = _browser_authenticate(page, base_url, result)
            if auth_ok:
                _browser_browse_views(page, result)
                _browser_session_reset(page, base_url, result)
            else:
                for name in ("browser_browse_views", "browser_session_reset"):
                    result.record(name, "failed", error="authentication did not complete")
        finally:
            browser.close()


def _browser_authenticate(page: Any, base_url: str, result: Result) -> bool:
    try:
        page.goto(base_url, wait_until="networkidle")
        page.get_by_label("Operator token").fill(GATE_TOKEN)
        page.get_by_role("button", name="Enter studio").click()
        page.wait_for_selector("text=Studio pulse", timeout=10000)
        result.record("browser_authentication", "passed")
        return True
    except Exception as exc:
        result.record("browser_authentication", "failed", error=str(exc))
        return False


def _click_nav(page: Any, label: str) -> None:
    """Click a primary nav link via JavaScript to avoid React re-render detachment."""
    page.evaluate(
        """([label]) => {
            const links = Array.from(document.querySelectorAll('a.nav-link'));
            const link = links.find(a => a.textContent.includes(label));
            if (!link) throw new Error('nav link not found: ' + label);
            link.click();
        }""",
        [label],
    )


def _browser_browse_views(page: Any, result: Result) -> None:
    try:
        checks: list[str] = []
        for label in ("Library", "Jobs", "Operators"):
            _click_nav(page, label)
            page.wait_for_load_state("networkidle")
            checks.append(label)
        result.record("browser_browse_views", "passed", evidence={"views": checks})
    except Exception as exc:
        result.record("browser_browse_views", "failed", error=str(exc))


def _browser_session_reset(page: Any, base_url: str, result: Result) -> None:
    try:
        # Navigate to the Library view and let it load once.
        _click_nav(page, "Library")
        page.wait_for_load_state("networkidle")

        # Intercept the library list request with a 401, simulating a revoked
        # token on the server side.
        def _fulfill_401(route: Any) -> None:
            route.fulfill(
                status=401,
                content_type="application/json",
                body=json.dumps({"error": {"code": "invalid_token", "message": "expired"}}),
            )

        page.route("**/api/songs*", _fulfill_401)

        # Reloading the current route triggers the protected list request again;
        # the client should observe the 401 exactly once and reset the session.
        page.reload(wait_until="networkidle")
        page.wait_for_selector("h1:has-text('listen closer')", timeout=5000)

        page.unroute("**/api/songs*", _fulfill_401)
        result.record("browser_session_reset", "passed")
    except Exception as exc:
        result.record("browser_session_reset", "failed", error=str(exc))


def run_gate(
    *,
    web_dist_dir: Path | None,
    skip_browser: bool,
    keep_data: bool,
) -> Result:
    result = Result()
    work_dir = Path(tempfile.mkdtemp(prefix="audio-platform-release-gate-"))
    data_dir = work_dir / "data"
    music_root = work_dir / "music"
    log_dir = work_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    server = ApiServer(
        port=port,
        data_dir=data_dir,
        music_root=music_root,
        web_dist_dir=web_dist_dir,
    )

    try:
        server.start()

        # Always-run API/backend scenarios.
        for name, fn in (
            ("authenticate", _scenario_authenticate),
            ("browse_views", _scenario_browse_views),
            ("upload_import", _scenario_upload_import),
            ("job_lifecycle", _scenario_job_lifecycle),
            ("session_reset", _scenario_session_reset),
            ("schema_signature", _scenario_schema_signature),
        ):
            try:
                fn(server, result)
            except GateError as exc:
                result.record(name, "failed", error=str(exc))

        # Repository-owned helper scripts.
        for name, fn in (
            ("backup_restore", _scenario_backup_restore),
            ("rollback_rehearsal", _scenario_rollback_rehearsal),
        ):
            try:
                fn(result)
            except GateError as exc:
                result.record(name, "failed", error=str(exc))

        # Secret scans.
        _scenario_no_secrets_in_dist(web_dist_dir, result)
        _scenario_no_secrets_in_logs(log_dir, result)

        # Optional browser scenarios.
        if not skip_browser:
            _run_browser_scenarios(server.base_url, result)
        else:
            for name in ("browser_authentication", "browser_browse_views", "browser_session_reset"):
                result.record(name, "not_configured", error="--skip-browser was passed")

    except GateError as exc:
        result.record("gate_setup", "failed", error=str(exc))
    finally:
        server.stop()
        if not keep_data:
            shutil.rmtree(work_dir, ignore_errors=True)

    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--web-dist-dir",
        type=Path,
        default=None,
        help="path to the built ops-web dist (enables production-profile and bundle scans)",
    )
    parser.add_argument(
        "--skip-browser",
        action="store_true",
        help="skip Playwright browser scenarios",
    )
    parser.add_argument(
        "--keep-data",
        action="store_true",
        help="do not delete the temporary work directory on exit",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="emit the result as JSON",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = run_gate(
        web_dist_dir=args.web_dist_dir,
        skip_browser=args.skip_browser,
        keep_data=args.keep_data,
    )
    if args.as_json:
        print(json.dumps(result.summary(), ensure_ascii=False, sort_keys=True))
    else:
        summary = result.summary()
        print(
            f"release gate: {summary['passed']} passed, {summary['failed']} failed, "
            f"{summary['not_configured']} not configured"
        )
        for name, status in result.scenarios.items():
            print(f"  {name}: {status}")
        for name, error in result.errors.items():
            print(f"  {name} error: {error}")
    return result.exit_code()


if __name__ == "__main__":
    raise SystemExit(main())
