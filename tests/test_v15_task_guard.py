"""Guard the v1.5 baseline freeze and the unique task-status source (P0-00).

`docs/implementation/v1.5/STATUS.md` is the single status source for the 46
atomic v1.5 tasks, and `docs/implementation/v1.5/BASELINE.md` freezes the
reproducible v1.4 baseline (HEAD + lockfile identity). These guards keep both
mechanically verifiable and keep the resolved `adapters.runtime` blocker from
regressing.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V15_DIR = ROOT / "docs" / "implementation" / "v1.5"
STATUS_FILE = V15_DIR / "STATUS.md"
BASELINE_FILE = V15_DIR / "BASELINE.md"
TASK_FILES = sorted(V15_DIR.glob("tasks/*/P*.md"))

FROZEN_HEAD = "0a70f20fa7546f1e40e9c719fc3bdff1cc7a3e98"
LOCKFILE_SHA256_RE = re.compile(r"sha256 `?([0-9a-f]{64})`?")

# Resolved by P0-00: this shared runtime package must never disappear again
# while ops-api/worker/tests still import `adapters.runtime`.
ADAPTERS_RUNTIME_FILES = (
    "packages/adapters/src/adapters/runtime/__init__.py",
    "packages/adapters/src/adapters/runtime/health.py",
    "packages/adapters/src/adapters/runtime/settings.py",
)

TASK_ID_RE = re.compile(r"^P[0-3]-\d{2}$")


def _task_id(path: Path) -> str:
    return path.name.split("_", 1)[0]


def _status_table() -> dict[str, set[str]]:
    """Parse the STATUS.md table into ``{task_id: {dependency_ids}}``."""
    table: dict[str, set[str]] = {}
    for line in STATUS_FILE.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| P"):
            continue
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) < 5 or not TASK_ID_RE.match(cells[1]):
            continue
        task_id, _, depends_cell, _title = cells[1], cells[2], cells[3], cells[4:]
        if depends_cell in {"", "无", "-"}:
            deps: set[str] = set()
        else:
            deps = {dep.strip() for dep in depends_cell.split(",") if dep.strip()}
        table[task_id] = deps
    return table


def test_status_table_is_the_unique_status_source() -> None:
    assert STATUS_FILE.is_file(), "STATUS.md must exist as the unique v1.5 status source"
    table = _status_table()
    assert table, "STATUS.md task table must not be empty"


def test_status_table_matches_task_files_one_to_one() -> None:
    table = _status_table()
    file_ids = {_task_id(path) for path in TASK_FILES}
    assert file_ids == set(table), (
        f"task files and STATUS.md disagree: only-in-files={sorted(file_ids - set(table))} "
        f"only-in-status={sorted(set(table) - file_ids)}"
    )


def test_status_dependencies_reference_known_tasks() -> None:
    table = _status_table()
    unknown = {
        (task_id, dep)
        for task_id, deps in table.items()
        for dep in deps
        if not TASK_ID_RE.match(dep) or dep not in table
    }
    assert not unknown, f"STATUS.md rows reference unknown dependency tasks: {sorted(unknown)}"


def test_baseline_freeze_record_is_reproducible() -> None:
    assert BASELINE_FILE.is_file(), "BASELINE.md must exist as the frozen v1.4 baseline record"
    text = BASELINE_FILE.read_text(encoding="utf-8")
    assert FROZEN_HEAD in text, "BASELINE.md must record the frozen HEAD commit"
    assert LOCKFILE_SHA256_RE.search(text), "BASELINE.md must record the uv.lock sha256"
    assert "make arch" in text and "uv run pytest -q" in text, (
        "BASELINE.md must record the architecture-gate and full-suite test entry points"
    )


def test_shared_runtime_package_stays_present() -> None:
    missing = [path for path in ADAPTERS_RUNTIME_FILES if not (ROOT / path).is_file()]
    assert not missing, f"adapters.runtime files went missing again: {missing}"
