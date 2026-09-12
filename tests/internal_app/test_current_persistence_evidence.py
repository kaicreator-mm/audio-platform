from __future__ import annotations

import ast
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/internal-app/current-persistence.json"
SQL = ROOT / "infra/postgres/001_phase2_foundation.sql"
POSTGRES = ROOT / "packages/adapters/src/adapters/storage/postgres.py"


def _load() -> dict[str, Any]:
    value = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return value


def _current_tables() -> set[str]:
    return set(
        re.findall(r"CREATE TABLE IF NOT EXISTS\s+([a-z_][a-z0-9_]*)", SQL.read_text(), re.I)
    )


def _public_methods() -> dict[str, list[str]]:
    tree = ast.parse(POSTGRES.read_text(encoding="utf-8"))
    names = {
        "PostgresEventOutbox",
        "PostgresAggregateStore",
        "PostgresArtifactStore",
        "PostgresQuotaLedger",
    }
    result: dict[str, list[str]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name not in names:
            continue
        result[node.name] = sorted(
            child.name
            for child in node.body
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            and not child.name.startswith("_")
        )
    return result


def test_persistence_evidence_matches_current_schema_and_public_adapters() -> None:
    data = _load()
    assert data["schema"] == "audio-platform.current-persistence/v1"
    datetime.fromisoformat(data["observed_at"])

    tables = data["tables"]
    assert isinstance(tables, list) and len(tables) == len(set(tables))
    assert set(tables) == _current_tables()
    assert len(tables) >= 10

    adapters = data["adapters"]
    assert isinstance(adapters, list)
    observed = {entry["class"]: entry for entry in adapters}
    assert set(observed) == set(_public_methods())
    for class_name, methods in _public_methods().items():
        assert set(observed[class_name]["methods"]) == set(methods)
        assert observed[class_name]["module"] == "adapters.storage.postgres"
        assert observed[class_name]["state"]


def test_persistence_evidence_records_constraints_transactions_and_unknowns() -> None:
    data = _load()
    assert data["constraints"]
    assert data["transactions"]
    for transaction in data["transactions"]:
        assert set(transaction) == {"boundary", "behavior"}
        assert transaction["boundary"]
        assert isinstance(transaction["behavior"], list) and transaction["behavior"]
    assert data["callers"]
    assert data["covering_tests"]
    assert data["unknowns"]

    for source in data["sources"]:
        assert set(source) == {"path", "sha256"}
        path = ROOT / source["path"]
        assert path.is_file()
        assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]

    sql = SQL.read_text(encoding="utf-8")
    assert "reject_immutable_update_or_delete" in sql
    assert "validate_version_artifact_type" in sql
    serialized = json.dumps(data, ensure_ascii=False)
    assert not re.search(r"(?i)\b(?:TBD|TODO)\b|<placeholder>", serialized)
