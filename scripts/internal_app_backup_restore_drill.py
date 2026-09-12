"""Run a synthetic, local backup/restore drill for the internal app.

This is deliberately a repository-owned test utility, not a production backup
manager.  It creates a disposable SQLite application database and local
filesystem objects, snapshots only the application rows plus ``assets/`` and
``artifacts/`` prefixes, restores them into a second directory, and verifies
every recorded row/object hash.  It never connects to or mutates the external
Compose project and never deletes a caller-owned path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import tempfile
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

MAX_DRILL_SECONDS = 15 * 60
SCHEMA = "audio-platform.internal-app-backup-drill/v1"


class BackupDrillError(RuntimeError):
    """A synthetic backup/restore invariant failed."""


def run_drill(work_dir: Path, *, run_id: str = "synthetic") -> dict[str, Any]:
    """Create, snapshot, restore, and verify an isolated synthetic fixture."""

    _validate_run_id(run_id)
    started = time.monotonic()
    root = work_dir.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    source = root / "source"
    backup = root / "backup"
    restored = root / "restored"
    for directory in (source, backup, restored):
        directory.mkdir()
    source_db = source / "application.sqlite3"
    source_objects = source / "objects"
    source_objects.mkdir()
    _seed_fixture(source_db, source_objects, run_id)
    source_snapshot = _snapshot(source_db, source_objects)

    backup_db = backup / "application.sqlite3"
    backup_objects = backup / "objects"
    backup_objects.mkdir()
    _backup_sqlite(source_db, backup_db)
    backup_objects_snapshot = _copy_objects(source_objects, backup_objects)
    if backup_objects_snapshot != source_snapshot["objects"]:
        raise BackupDrillError("backup object manifest differs from source")

    restored_db = restored / "application.sqlite3"
    restored_objects = restored / "objects"
    restored_objects.mkdir()
    shutil.copy2(backup_db, restored_db)
    restored_objects_snapshot = _copy_objects(backup_objects, restored_objects)
    restored_snapshot = _snapshot(restored_db, restored_objects)
    if restored_objects_snapshot != source_snapshot["objects"]:
        raise BackupDrillError("restore object manifest differs from source")
    if (
        restored_snapshot["records"] != source_snapshot["records"]
        or restored_snapshot["objects"] != source_snapshot["objects"]
    ):
        raise BackupDrillError("restored database/object manifest differs from source")
    if _sha256(source_db) != source_snapshot["database_sha256"]:
        raise BackupDrillError("source database changed during drill")
    if _copy_objects(source_objects, root / "source-integrity-check") != source_snapshot["objects"]:
        raise BackupDrillError("source objects changed during drill")

    elapsed = time.monotonic() - started
    if elapsed > MAX_DRILL_SECONDS:
        raise BackupDrillError("synthetic backup drill exceeded 15 minutes")
    return {
        "schema": SCHEMA,
        "run_id": run_id,
        "status": "passed",
        "database_sha256": source_snapshot["database_sha256"],
        "record_count": source_snapshot["record_count"],
        "object_count": len(source_snapshot["objects"]),
        "source_intact": True,
        "elapsed_seconds": round(elapsed, 3),
    }


def _seed_fixture(database: Path, object_root: Path, run_id: str) -> None:
    records = (
        (f"song-{run_id}", "song", f"Synthetic song {run_id}"),
        (f"asset-{run_id}", "asset", "audio-assets fixture"),
        (f"job-{run_id}", "job", "succeeded"),
    )
    connection = sqlite3.connect(database)
    try:
        connection.execute(
            "CREATE TABLE fixture_records ("
            "id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL)"
        )
        connection.executemany("INSERT INTO fixture_records VALUES (?, ?, ?)", records)
        connection.commit()
    finally:
        connection.close()
    for relative, payload in (
        (Path("assets") / f"{run_id}.bin", f"asset:{run_id}".encode()),
        (Path("artifacts") / f"{run_id}.json", json.dumps({"run_id": run_id}).encode()),
    ):
        destination = object_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payload)


def _backup_sqlite(source: Path, destination: Path) -> None:
    source_connection = sqlite3.connect(source)
    destination_connection = sqlite3.connect(destination)
    try:
        source_connection.backup(destination_connection)
    finally:
        destination_connection.close()
        source_connection.close()


def _snapshot(database: Path, object_root: Path) -> dict[str, Any]:
    connection = sqlite3.connect(database)
    try:
        records = connection.execute(
            "SELECT id, kind, payload FROM fixture_records ORDER BY id"
        ).fetchall()
    finally:
        connection.close()
    return {
        "database_sha256": _sha256(database),
        "record_count": len(records),
        "records": [
            {
                "id": str(record[0]),
                "kind": str(record[1]),
                "payload_sha256": hashlib.sha256(str(record[2]).encode()).hexdigest(),
            }
            for record in records
        ],
        "objects": _object_manifest(object_root),
    }


def _copy_objects(source: Path, destination: Path) -> list[dict[str, Any]]:
    destination.mkdir(parents=True, exist_ok=True)
    for path in _object_files(source):
        relative = path.relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return _object_manifest(destination)


def _object_manifest(root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for path in _object_files(root):
        relative = path.relative_to(root).as_posix()
        data = path.read_bytes()
        entries.append(
            {
                "path": relative,
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    return entries


def _object_files(root: Path) -> Iterable[Path]:
    for path in sorted(root.rglob("*")):
        if (
            path.is_file()
            and path.parts[-2:]
            and path.relative_to(root).parts[0]
            in {
                "assets",
                "artifacts",
            }
        ):
            yield path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_run_id(run_id: str) -> None:
    if (
        not run_id
        or not run_id.isascii()
        or not run_id.islower()
        or not run_id.replace("-", "").isalnum()
    ):
        raise BackupDrillError("run_id must contain lowercase ASCII letters, digits, or hyphens")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--run-id", default="synthetic")
    parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    temporary: tempfile.TemporaryDirectory[str] | None = None
    try:
        if args.work_dir is None:
            temporary = tempfile.TemporaryDirectory(prefix="audio-platform-backup-drill-")
            work_dir = Path(temporary.name)
        else:
            work_dir = args.work_dir
        result = run_drill(work_dir, run_id=args.run_id)
    except (BackupDrillError, OSError, sqlite3.Error) as exc:
        print(f"backup/restore drill failed: {exc}")
        return 1
    finally:
        if temporary is not None:
            temporary.cleanup()
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    else:
        print(
            f"backup/restore drill passed: run_id={result['run_id']} "
            f"records={result['record_count']} objects={result['object_count']} "
            f"elapsed_seconds={result['elapsed_seconds']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
