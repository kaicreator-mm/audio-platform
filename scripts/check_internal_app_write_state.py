"""Check that a task is starting from the latest ordered write state."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK_ID = re.compile(r"^LUN-(?:PRE|DOC|INF|DB|OBJ|JOB|APP|API|WEB|OPS|PH2|PILOT)-\d{2}$")
STATUS = re.compile(r"^Status: (active|blocked|complete)$", re.MULTILINE)
CHANGED = re.compile(
    r"^- `([^`]+)`: before `([^`]*)`; after `([^`]*)`; "
    r"porcelain status before `([^`]*)`; porcelain status after `([^`]*)`$",
    re.MULTILINE,
)
HASH = re.compile(r"^[0-9a-f]{64}$")


class WriteStateError(ValueError):
    """The plan, baseline, or result records cannot be interpreted."""


def _relative_path(value: object, *, required: bool = False) -> Path:
    if not isinstance(value, str) or not value or "\x00" in value:
        raise WriteStateError("invalid path")
    candidate = Path(value)
    if candidate.is_absolute():
        raise WriteStateError("absolute path")
    try:
        resolved = (ROOT / candidate).resolve()
        resolved.relative_to(ROOT.resolve())
    except (OSError, ValueError) as exc:
        raise WriteStateError("path escapes repository") from exc
    if required and not resolved.exists():
        raise WriteStateError("path is missing")
    return resolved


def _expand_refs(raw: str) -> set[str]:
    if raw == "none":
        return set()
    refs: set[str] = set()
    for group in (part.strip() for part in raw.split(";") if part.strip()):
        pieces = group.split("/")
        match = re.fullmatch(r"([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*)-(\d{2})", pieces[0])
        if match is None:
            raise WriteStateError("dependency group is malformed")
        prefix, first = match.groups()
        refs.add(f"LUN-{prefix}-{first}")
        for suffix in pieces[1:]:
            if not re.fullmatch(r"\d{2}", suffix):
                raise WriteStateError("dependency suffix is malformed")
            refs.add(f"LUN-{prefix}-{suffix}")
    return refs


def _load_plan(
    path_value: str,
) -> tuple[dict[str, set[str]], dict[str, set[str]], dict[str, set[str]]]:
    path = _relative_path(path_value, required=True)
    rows: dict[str, set[str]] = {}
    writes: dict[str, set[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| LUN-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 5 or not TASK_ID.fullmatch(cells[0]):
            raise WriteStateError("plan task row is malformed")
        task_id = cells[0]
        if task_id in rows:
            raise WriteStateError("duplicate plan task")
        dependencies = {
            dependency
            for dependency in _expand_refs(cells[2])
            if not dependency.startswith(("LUN-HCD-", "LUN-HUMAN-"))
        }
        rows[task_id] = dependencies
        for exact_path in re.findall(r"`([^`]+)`", cells[3]):
            if Path(exact_path).is_absolute():
                raise WriteStateError("plan write path is absolute")
            writes.setdefault(exact_path.replace("\\", "/"), set()).add(task_id)
    if not rows:
        raise WriteStateError("plan has no task rows")
    for task_id, dependencies in rows.items():
        if any(dependency not in rows for dependency in dependencies):
            raise WriteStateError(f"{task_id} references a missing task")
    indegree = {task_id: len(dependencies) for task_id, dependencies in rows.items()}
    children: dict[str, set[str]] = defaultdict(set)
    for task_id, dependencies in rows.items():
        for dependency in dependencies:
            children[dependency].add(task_id)
    queue = deque(task_id for task_id, degree in indegree.items() if degree == 0)
    order: list[str] = []
    while queue:
        task_id = queue.popleft()
        order.append(task_id)
        for child in children[task_id]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if len(order) != len(rows):
        raise WriteStateError("plan dependency cycle")
    return rows, writes, children


def _load_baseline(path_value: str) -> dict[str, dict[str, str]]:
    path = _relative_path(path_value, required=True)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WriteStateError("baseline is not valid JSON") from exc
    if not isinstance(value, dict) or value.get("schema") != "audio-platform.current-baseline/v1":
        raise WriteStateError("baseline schema is invalid")
    records = value.get("write_targets")
    if not isinstance(records, list) or not records:
        raise WriteStateError("baseline write_targets are missing")
    result: dict[str, dict[str, str]] = {}
    for record in records:
        if not isinstance(record, dict):
            raise WriteStateError("baseline record is malformed")
        name = record.get("path")
        state = record.get("state")
        status = record.get("porcelain_status")
        if not isinstance(name, str) or not isinstance(state, str) or not isinstance(status, str):
            raise WriteStateError("baseline record fields are malformed")
        normalized = name.replace("\\", "/")
        if normalized in result or state not in {"absent", "present"}:
            raise WriteStateError("baseline record is duplicated or has invalid state")
        if state == "present":
            digest = record.get("sha256")
            if not isinstance(digest, str) or not HASH.fullmatch(digest):
                raise WriteStateError("baseline hash is malformed")
            result[normalized] = {"state": state, "sha256": digest, "porcelain": status}
        else:
            result[normalized] = {"state": state, "sha256": "", "porcelain": status}
    return result


def _result_records(result_dir_value: str, task_id: str) -> dict[str, dict[str, str]]:
    result_dir = result_dir_value.rstrip("/\\")
    result_path = _relative_path(f"{result_dir}/{task_id}.md", required=True)
    text = result_path.read_text(encoding="utf-8")
    match = STATUS.search(text)
    if match is None or match.group(1) != "complete":
        raise WriteStateError("predecessor result is not complete")
    records: dict[str, dict[str, str]] = {}
    for path, _before, after, _before_status, after_status in CHANGED.findall(text):
        normalized = path.replace("\\", "/")
        if normalized in records:
            raise WriteStateError("predecessor result repeats a file")
        if after == "absent":
            records[normalized] = {"state": "absent", "sha256": "", "porcelain": after_status}
        elif HASH.fullmatch(after):
            records[normalized] = {"state": "present", "sha256": after, "porcelain": after_status}
        else:
            raise WriteStateError("predecessor result hash is malformed")
    if not records:
        raise WriteStateError("predecessor result has no changed files")
    return records


def _ancestors(task_id: str, dependencies: dict[str, set[str]]) -> set[str]:
    found: set[str] = set()
    stack = list(dependencies[task_id])
    while stack:
        dependency = stack.pop()
        if dependency in found:
            continue
        found.add(dependency)
        stack.extend(dependencies[dependency])
    return found


def _current_state(relative_path: str) -> dict[str, str]:
    path = ROOT / relative_path
    if path.is_file():
        state = "present"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        state = "absent"
        digest = ""
    try:
        completed = subprocess.run(
            ["git", "status", "--short", "--untracked-files=all", "--", relative_path],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
    except OSError:
        status = ""
    else:
        status = ""
        for line in completed.stdout.splitlines():
            if line and len(line) >= 3:
                status = line[:2]
                break
    return {"state": state, "sha256": digest, "porcelain": status}


def _latest_writer(
    task_id: str,
    path: str,
    dependencies: dict[str, set[str]],
    writers: dict[str, set[str]],
) -> str | None:
    candidates = writers.get(path, set()) & _ancestors(task_id, dependencies)
    if not candidates:
        return None
    latest = [
        candidate
        for candidate in candidates
        if not any(
            candidate != other and candidate in _ancestors(other, dependencies)
            for other in candidates
        )
    ]
    if len(latest) != 1:
        raise WriteStateError("shared write has no unique latest predecessor")
    return latest[0]


def check(plan: str, baseline: str, results_dir: str, task_id: str) -> tuple[int, list[str]]:
    try:
        if not TASK_ID.fullmatch(task_id):
            raise WriteStateError("task id is malformed")
        dependencies, writers, _children = _load_plan(plan)
        if task_id not in dependencies:
            raise WriteStateError("task id is not in the plan")
        baseline_records = _load_baseline(baseline)
        task_paths = sorted(path for path, owners in writers.items() if task_id in owners)
        if not task_paths:
            raise WriteStateError("task has no exact write paths")
        messages: list[str] = []
        for path in task_paths:
            if path not in baseline_records:
                raise WriteStateError("plan path is absent from baseline")
            predecessor = _latest_writer(task_id, path, dependencies, writers)
            expected = baseline_records[path]
            if predecessor is not None:
                expected = _result_records(results_dir, predecessor).get(path, {})
                if not expected:
                    raise WriteStateError("predecessor result does not record the shared path")
            actual = _current_state(path)
            if actual != expected:
                messages.append(f"{path}: overlap")
            else:
                messages.append(f"{path}: ok")
        if any(message.endswith(": overlap") for message in messages):
            return 6, messages
        return 0, messages
    except (OSError, UnicodeDecodeError, WriteStateError, json.JSONDecodeError):
        return 2, ["invalid"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--task", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    code, messages = check(args.plan, args.baseline, args.results_dir, args.task)
    for message in messages:
        print(message)
    return code


if __name__ == "__main__":
    sys.exit(main())
