"""Reconcile native contracts and edges for this exact plan. Read only unless --apply."""

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = "kaicreator-mm/audio-platform"
BASELINE_SHA = "853a058eb675aa003f88dc55666c3a1e80bc4d4f"
PLAN_ROOT = "docs/implementation/mixstudio-r3/"
BODY_MARKER = "<!-- ads:github -->\n```yaml\n"


def gh(*args: str):
    return json.loads(subprocess.check_output(["gh", *args]).decode("utf-8"))


def need(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def parse_contract(body: str, task_id: str) -> dict:
    normalized = body.replace("\r\n", "\n")
    need(BODY_MARKER in normalized, f"missing machine contract {task_id}")
    payload_text = normalized.split(BODY_MARKER, 1)[1].split("\n```", 1)[0]
    payload = json.loads(payload_text)
    need(payload.get("schema") == "ads/github/v3", f"wrong contract schema {task_id}")
    need(payload.get("kind") == "work_item", f"wrong contract kind {task_id}")
    data = payload["data"]
    need(data.get("profile") == "type:task", f"wrong profile {task_id}")
    return data["contract"]


def validate_contract(task: dict, issue: dict, sha: str, body: str) -> None:
    task_id = task["id"]
    contract = parse_contract(body, task_id)
    need(contract["task_id"] == f"MSR3-{task_id}", f"wrong task_id {task_id}")
    need(contract["goal"] == task["output"], f"goal mismatch {task_id}")
    need(contract["acceptance"] == [task["accept"]], f"acceptance mismatch {task_id}")
    expected_writes = [f"mixstudio/{path}" for path in task["write"]]
    need(contract["allowed_changes"] == expected_writes, f"write-set mismatch {task_id}")
    expected_dependencies = [f"MSR3-{dep}" for dep in task["deps"]]
    need(contract["dependencies"] == expected_dependencies, f"contract deps mismatch {task_id}")
    need(contract["integration_target"] == "version/mixstudio-r3", f"wrong target {task_id}")
    need(contract["baseline_sha"] == BASELINE_SHA, f"wrong baseline {task_id}")
    need(contract["review_policy"] == "required", f"wrong review policy {task_id}")
    need(contract["agent_freedom"] == "F1_BOUNDED_IMPLEMENTATION", f"wrong freedom {task_id}")
    need(contract["jit_branch"] is True, f"JIT branch not enabled {task_id}")
    task_pack_ref = contract["task_pack_ref"]
    need(f"/{sha}/" in task_pack_ref, f"task pack SHA mismatch {task_id}")
    need(task_pack_ref.endswith(f"{PLAN_ROOT}TASKS.md"), f"wrong task pack path {task_id}")
    need("父版本 #4" in body, f"wrong parent {task_id}")
    requirement_match = re.search(r"^需求 ((?:R\d\d ?)+)。", body, re.MULTILINE)
    need(requirement_match is not None, f"missing requirement mapping {task_id}")
    need(
        requirement_match.group(1).split() == task["requirements"],
        f"requirement mismatch {task_id}",
    )
    need((issue.get("type") or {}).get("name") == "Task", f"wrong native type {task_id}")
    labels = {label["name"] for label in issue["labels"]}
    need({"review:required", "risk:high"} <= labels, f"missing labels {task_id}")
    states = {label for label in labels if label.startswith("state:")}
    need(len(states) == 1, f"workflow state is not unique {task_id}: {sorted(states)}")


def main(sha: str, apply: bool = False) -> None:
    need(re.fullmatch("[0-9a-f]{40}", sha) is not None, "expected full SHA")
    plan_dir = Path(__file__).resolve().parent
    for name in ["dag.json", "bind.py"]:
        expected = subprocess.check_output(["git", "show", f"{sha}:{PLAN_ROOT}{name}"])
        actual = (plan_dir / name).read_bytes().replace(b"\r\n", b"\n")
        need(expected == actual, f"changed {name}")

    tasks = json.loads((plan_dir / "dag.json").read_text(encoding="utf-8"))
    rows = gh(
        "issue",
        "list",
        "-R",
        REPO,
        "--state",
        "all",
        "--limit",
        "1000",
        "--search",
        '"MixStudio R3" in:title',
        "--json",
        "number,title,body",
    )
    issues = {}
    for task in tasks:
        task_id = task["id"]
        title = f"[MixStudio R3] {task_id} {task['title']}"
        hits = [row for row in rows if row["title"] == title and sha in row["body"]]
        need(len(hits) == 1, f"ambiguous or missing {task_id}")
        issue = gh("api", f"repos/{REPO}/issues/{hits[0]['number']}")
        need(issue["title"] == title and "pull_request" not in issue, task_id)
        validate_contract(task, issue, sha, issue["body"])
        issues[task_id] = issue

    def dependency_diff() -> list[tuple[str, str, str]]:
        missing = []
        for task in tasks:
            task_id = task["id"]
            path = f"repos/{REPO}/issues/{issues[task_id]['number']}/dependencies/blocked_by"
            pages = gh("api", "--paginate", "--slurp", path)
            current = {item["id"] for page in pages for item in page}
            expected = {issues[dependency]["id"] for dependency in task["deps"]}
            need(current <= expected, f"unexpected dependencies {task_id}")
            missing.extend(
                (task_id, dependency, path)
                for dependency in task["deps"]
                if issues[dependency]["id"] not in current
            )
        return missing

    todo = dependency_diff()
    print("Missing", [(task_id, dependency) for task_id, dependency, _ in todo])
    if apply:
        for _, dependency, path in todo:
            gh("api", "--method", "POST", path, "-F", f"issue_id={issues[dependency]['id']}")
        need(not dependency_diff(), "read-back mismatch")
    elif todo:
        raise SystemExit(2)
    print("Native contracts and dependency sets match. No readiness asserted.")


if __name__ == "__main__":
    need(
        len(sys.argv) == 2 or len(sys.argv) == 3 and sys.argv[2] == "--apply",
        "bind.py SHA [--apply]",
    )
    main(sys.argv[1], len(sys.argv) == 3)
