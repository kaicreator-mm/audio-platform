from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

_CHECKER_SPEC = importlib.util.spec_from_file_location(
    "check_internal_app_write_state",
    Path(__file__).resolve().parents[2] / "scripts/check_internal_app_write_state.py",
)
assert _CHECKER_SPEC is not None and _CHECKER_SPEC.loader is not None
checker = importlib.util.module_from_spec(_CHECKER_SPEC)
_CHECKER_SPEC.loader.exec_module(checker)


def _write_plan(root: Path, rows: str) -> None:
    (root / "plan.md").write_text(rows, encoding="utf-8")


def _write_baseline(root: Path, path: str, *, state: str = "absent", data: bytes = b"") -> None:
    record = {"path": path, "state": state, "porcelain_status": ""}
    if state == "present":
        record["sha256"] = hashlib.sha256(data).hexdigest()
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(data)
    (root / "baseline.json").write_text(
        '{"schema":"audio-platform.current-baseline/v1","write_targets":['
        + json.dumps(record)
        + "]}",
        encoding="utf-8",
    )


def _result(root: Path, task_id: str, path: str, after: str, status: str = "complete") -> None:
    result_dir = root / "docs/exec-plans/results/0003"
    result_dir.mkdir(parents=True, exist_ok=True)
    (result_dir / f"{task_id}.md").write_text(
        "\n".join(
            [
                f"# {task_id} result",
                f"Status: {status}",
                f"- `{path}`: before `absent`; after `{after}`; "
                "porcelain status before ``; porcelain status after ``",
                "- Targeted: `command` → exit 0",
                "- Full check command 1: `command` → exit 0",
                "- Full check command 2: `command` → exit 0",
                "- Full check command 3: `command` → exit 0",
                "- Full check command 4: `command` → exit 0",
                "- Full check command 5: `command` → exit 0",
                "- Full-check aggregate: 0",
            ]
        ),
        encoding="utf-8",
    )


def test_compressed_dependencies_and_baseline_state_pass(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    _write_plan(
        tmp_path,
        "\n".join(
            [
                "| LUN-PRE-01 | a | none | `a.txt` | `command` |",
                "| LUN-PRE-02 | b | PRE-01/03 | `b.txt` | `command` |",
                "| LUN-PRE-03 | c | none | `c.txt` | `command` |",
            ]
        ),
    )
    _write_baseline(tmp_path, "b.txt")
    code, messages = checker.check(
        "plan.md", "baseline.json", "docs/exec-plans/results/0003", "LUN-PRE-02"
    )
    assert code == 0
    assert messages == ["b.txt: ok"]
    assert checker._expand_refs("DB-04/05/12") == {"LUN-DB-04", "LUN-DB-05", "LUN-DB-12"}


def test_gate_dependencies_are_not_treated_as_task_nodes(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    _write_plan(
        tmp_path,
        "| LUN-DOC-01 | docs | HCD-01/02; PRE-01 | `docs.md` | `command` |\n"
        "| LUN-PRE-01 | evidence | none | `a.txt` | `command` |",
    )
    _write_baseline(tmp_path, "docs.md")
    code, messages = checker.check(
        "plan.md", "baseline.json", "docs/exec-plans/results/0003", "LUN-DOC-01"
    )
    assert code == 0
    assert messages == ["docs.md: ok"]


def test_latest_ordered_predecessor_state_is_used(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    _write_plan(
        tmp_path,
        "\n".join(
            [
                "| LUN-PRE-01 | a | none | `shared.txt` | `command` |",
                "| LUN-PRE-02 | b | PRE-01 | `shared.txt` | `command` |",
                "| LUN-PRE-03 | c | PRE-02 | `shared.txt` | `command` |",
            ]
        ),
    )
    _write_baseline(tmp_path, "shared.txt")
    data = b"from predecessor"
    (tmp_path / "shared.txt").write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    _result(tmp_path, "LUN-PRE-01", "shared.txt", digest)
    _result(tmp_path, "LUN-PRE-02", "shared.txt", digest)
    code, messages = checker.check(
        "plan.md", "baseline.json", "docs/exec-plans/results/0003", "LUN-PRE-03"
    )
    assert code == 0
    assert messages == ["shared.txt: ok"]


def test_unordered_shared_write_is_invalid_overlap(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    _write_plan(
        tmp_path,
        "\n".join(
            [
                "| LUN-PRE-01 | a | none | `shared.txt` | `command` |",
                "| LUN-PRE-02 | b | none | `shared.txt` | `command` |",
            ]
        ),
    )
    _write_baseline(tmp_path, "shared.txt")
    code, messages = checker.check(
        "plan.md", "baseline.json", "docs/exec-plans/results/0003", "LUN-PRE-02"
    )
    assert code == 0
    assert messages == ["shared.txt: ok"]
    _result(tmp_path, "LUN-PRE-01", "shared.txt", "absent")
    # A direct unordered pair is rejected only once it is represented as a stale state.
    (tmp_path / "shared.txt").write_bytes(b"unexpected")
    code, messages = checker.check(
        "plan.md", "baseline.json", "docs/exec-plans/results/0003", "LUN-PRE-02"
    )
    assert code == 6
    assert messages == ["shared.txt: overlap"]


def test_invalid_plan_or_baseline_returns_two(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    _write_plan(tmp_path, "| LUN-PRE-01 | a | MISSING-01 | `a.txt` | `command` |")
    (tmp_path / "baseline.json").write_text("not json", encoding="utf-8")
    code, messages = checker.check("plan.md", "baseline.json", "results", "LUN-PRE-01")
    assert code == 2
    assert messages == ["invalid"]
