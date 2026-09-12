from __future__ import annotations

import ast
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/internal-app/current-execution-storage.json"


def _load() -> dict[str, Any]:
    value = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _methods(path: Path, class_name: str) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return {
                child.name
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                and not child.name.startswith("_")
            }
    raise AssertionError(f"missing class {class_name} in {path}")


def test_storage_evidence_matches_current_public_contracts_and_policies() -> None:
    data = _load()
    assert data["schema"] == "audio-platform.current-execution-storage/v1"
    datetime.fromisoformat(data["observed_at"])

    expected = {
        "ObjectStore": {
            "put",
            "put_file",
            "get",
            "iter_bytes",
            "hard_delete",
            "uri",
            "head",
            "exists",
            "copy",
            "get_range",
            "presign_get",
            "presign_put",
            "create_multipart",
            "presign_part",
            "complete_multipart",
            "abort_multipart",
            "restore_multipart",
        },
        "ManagedObjectStore": {
            "put",
            "put_file",
            "get",
            "iter_bytes",
            "hard_delete",
            "uri",
            "head",
            "exists",
            "copy",
            "get_range",
            "presign_get",
            "presign_put",
            "create_multipart",
            "presign_part",
            "complete_multipart",
            "abort_multipart",
            "restore_multipart",
            "sweep_expired",
            "deletion_audit",
        },
        "FilesystemObjectStore": {
            "root",
            "put",
            "put_file",
            "get",
            "iter_bytes",
            "hard_delete",
            "sweep_expired",
            "deletion_audit",
            "uri",
            "head",
            "exists",
            "copy",
            "get_range",
            "read_range",
            "presign_get",
            "presign_put",
            "create_multipart",
            "presign_part",
            "upload_part",
            "complete_multipart",
            "abort_multipart",
            "restore_multipart",
            "status",
            "health_check",
        },
        "S3ObjectStore": {
            "put",
            "put_file",
            "get",
            "iter_bytes",
            "hard_delete",
            "sweep_expired",
            "deletion_audit",
            "uri",
            "head",
            "exists",
            "copy",
            "get_range",
            "read_range",
            "presign_get",
            "presign_put",
            "create_multipart",
            "presign_part",
            "upload_part",
            "complete_multipart",
            "abort_multipart",
            "restore_multipart",
            "status",
            "health_check",
        },
        "S3Client": {
            "put_object",
            "get_object",
            "head_object",
            "delete_object",
            "list_objects_v2",
            "list_object_versions",
            "copy_object",
            "generate_presigned_url",
            "create_multipart_upload",
            "upload_part",
            "complete_multipart_upload",
            "abort_multipart_upload",
        },
    }
    paths = {
        "ObjectStore": ROOT / "packages/adapters/src/adapters/storage/base.py",
        "ManagedObjectStore": ROOT / "packages/adapters/src/adapters/storage/base.py",
        "FilesystemObjectStore": ROOT / "packages/adapters/src/adapters/storage/filesystem.py",
        "S3ObjectStore": ROOT / "packages/adapters/src/adapters/storage/s3.py",
        "S3Client": ROOT / "packages/adapters/src/adapters/storage/s3.py",
    }
    observed = {entry["name"]: entry for entry in data["object_methods"]}
    assert set(observed) == set(expected)
    for name, expected_methods in expected.items():
        assert set(observed[name]["methods"]) == expected_methods
        assert observed[name]["module"].startswith("adapters.storage.")
        if name == "ManagedObjectStore":
            actual = _methods(paths[name], name)
        else:
            actual = _methods(paths[name], name)
        if name == "ManagedObjectStore":
            actual |= _methods(paths["ObjectStore"], "ObjectStore")
        if name in {"ObjectStore", "S3Client"}:
            assert actual == expected_methods
        elif name in {"FilesystemObjectStore", "S3ObjectStore"}:
            assert actual == expected_methods
        else:
            assert actual == expected_methods

    policies = {entry["name"]: entry for entry in data["bucket_policies"]}
    assert policies == {
        "reference-ingestion": {
            "name": "reference-ingestion",
            "versioned": False,
            "ttl_seconds": 3600,
            "audit_deletions": True,
        },
        "primary": {
            "name": "primary",
            "versioned": True,
            "ttl_seconds": None,
            "audit_deletions": True,
        },
        "artifacts": {
            "name": "artifacts",
            "versioned": True,
            "ttl_seconds": None,
            "audit_deletions": True,
        },
        "training-pool": {
            "name": "training-pool",
            "versioned": True,
            "ttl_seconds": None,
            "audit_deletions": True,
        },
    }


def test_workflow_and_storage_evidence_records_callers_and_unknowns() -> None:
    data = _load()
    workflow_methods = {entry["name"]: set(entry["methods"]) for entry in data["workflow_starters"]}
    assert workflow_methods == {
        "StageWorkflowStarter": {"start"},
        "TemporalStageStarter": {"start"},
        "IdempotentStageStarter": {"start", "started"},
        "OutboxDispatcher": {"dispatch"},
    }
    assert data["outbox"]["implementations"] == ["InMemoryOutbox", "PostgresEventOutbox"]
    assert data["outbox"]["database_table"] == "stage_outbox_events"
    assert data["temporal_bridge"]["class"] == "TemporalStageStarter"
    assert data["callers"] and data["covering_tests"] and data["unknowns"]

    for source in data["sources"]:
        path = ROOT / source["path"]
        assert path.is_file()
        assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]

    serialized = json.dumps(data, ensure_ascii=False)
    assert not re.search(r"(?i)\b(?:TBD|TODO)\b|<placeholder>", serialized)
