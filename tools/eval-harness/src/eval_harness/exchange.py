"""Strict JSONL exchange for phase-0 manifests and eval runs.

The exchange module owns file syntax and envelope identity. Semantic evaluation
remains in :mod:`eval_harness.runner`, so the CLI and external collectors do
not grow a second implementation of gate rules.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from media_core import durable_reference

from .runner import (
    MANIFEST_SCHEMA,
    RUN_SCHEMA,
    DatasetManifest,
    EvalProtocol,
    EvalRun,
    EvalSpec,
    ManifestEntry,
    ObjectiveMeasure,
    Rating,
    _loaded_eval_protocol,
    _objective_sort_key,
    _rating_sort_key,
)


class EvalDataError(ValueError):
    """A manifest or run could not be parsed or bound to its identity."""

    def __init__(self, path: Path, message: str, line: int | None = None) -> None:
        location = f"{path}:line {line}" if line is not None else str(path)
        super().__init__(f"{location}: {message}")
        self.path = path
        self.line = line


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value!r} is not allowed")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read_rows(path: Path) -> list[tuple[int, dict[str, Any]]]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise EvalDataError(path, f"invalid UTF-8: {exc}") from exc
    except OSError as exc:
        raise EvalDataError(path, str(exc)) from exc
    if not text:
        raise EvalDataError(path, "empty file")
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()

    rows: list[tuple[int, dict[str, Any]]] = []
    for line_no, raw in enumerate(lines, start=1):
        if not raw.strip():
            raise EvalDataError(path, "blank JSONL line is not allowed", line_no)
        try:
            value = json.loads(
                raw,
                parse_constant=_reject_constant,
                object_pairs_hook=_reject_duplicate_keys,
            )
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise EvalDataError(path, f"invalid JSON: {exc}", line_no) from exc
        if not isinstance(value, dict):
            raise EvalDataError(path, "JSONL row must be an object", line_no)
        rows.append((line_no, value))
    return rows


def load_protocol(ref: str, *, root: Path = Path(".")) -> EvalProtocol:
    """Load and freeze one repository-relative canonical JSON protocol."""
    display_path = Path(ref)
    try:
        durable_reference(ref, "EvalProtocol.ref")
    except ValueError as exc:
        raise EvalDataError(display_path, str(exc)) from exc
    if urlsplit(ref).scheme:
        raise EvalDataError(
            display_path,
            "remote protocol references remain pending until a verified fetch seam exists",
        )

    path = Path(root).joinpath(*PurePosixPath(ref).parts)
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise EvalDataError(path, f"invalid UTF-8: {exc}") from exc
    except OSError as exc:
        raise EvalDataError(path, str(exc)) from exc
    try:
        content = json.loads(
            raw,
            parse_constant=_reject_constant,
            object_pairs_hook=_reject_duplicate_keys,
        )
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise EvalDataError(path, f"invalid protocol JSON: {exc}") from exc
    if not isinstance(content, dict):
        raise EvalDataError(path, "protocol JSON must be a top-level object")
    try:
        return _loaded_eval_protocol(ref, content)
    except (TypeError, ValueError) as exc:
        raise EvalDataError(path, f"protocol is not canonical data: {exc}") from exc


def _expect_fields(path: Path, line: int, row: dict[str, Any], expected: set[str]) -> None:
    actual = set(row)
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        details: list[str] = []
        if missing:
            details.append(f"missing field(s): {', '.join(missing)}")
        if extra:
            details.append(f"unknown field(s): {', '.join(extra)}")
        raise EvalDataError(path, "; ".join(details), line)


def _string(path: Path, line: int, row: dict[str, Any], key: str) -> str:
    value = row[key]
    if not isinstance(value, str) or not value or value.strip() != value:
        raise EvalDataError(
            path,
            f"{key} must be a non-empty string without leading/trailing whitespace",
            line,
        )
    return value


def _optional_string(path: Path, line: int, row: dict[str, Any], key: str) -> str | None:
    value = row[key]
    if value is None:
        return None
    if not isinstance(value, str) or not value or value.strip() != value:
        raise EvalDataError(
            path,
            f"{key} must be a non-empty string or null without leading/trailing whitespace",
            line,
        )
    return value


def _number(path: Path, line: int, row: dict[str, Any], key: str) -> float:
    value = row[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise EvalDataError(path, f"{key} must be a finite number", line)
    return float(value)


def _write_rows(path: Path, rows: list[dict[str, Any]]) -> Path:
    try:
        payload = "".join(
            json.dumps(
                row,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
            + "\n"
            for row in rows
        )
        payload.encode("utf-8")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
    except FileExistsError as exc:
        raise EvalDataError(path, "refusing to overwrite existing file") from exc
    except (OSError, TypeError, ValueError, UnicodeError) as exc:
        raise EvalDataError(path, f"cannot write JSONL: {exc}") from exc
    return path


_MANIFEST_HEADER_FIELDS = {"schema", "name", "version"}
_MANIFEST_ENTRY_FIELDS = {
    "item_id",
    "audio_hash",
    "storage_ref",
    "annotation_hash",
    "annotator_set",
    "split",
    "created_at",
    "licence",
}


def load_manifest(path: Path) -> DatasetManifest:
    path = Path(path)
    rows = _read_rows(path)
    header_line, header = rows[0]
    _expect_fields(path, header_line, header, _MANIFEST_HEADER_FIELDS)
    if header["schema"] != MANIFEST_SCHEMA:
        raise EvalDataError(path, f"unsupported schema {header['schema']!r}", header_line)
    name = _string(path, header_line, header, "name")
    version = _string(path, header_line, header, "version")

    entries: list[ManifestEntry] = []
    seen: set[str] = set()
    for line_no, row in rows[1:]:
        _expect_fields(path, line_no, row, _MANIFEST_ENTRY_FIELDS)
        item_id = _string(path, line_no, row, "item_id")
        if item_id in seen:
            raise EvalDataError(path, f"duplicate item_id {item_id!r}", line_no)
        seen.add(item_id)
        try:
            entries.append(
                ManifestEntry(
                    item_id=item_id,
                    audio_hash=_string(path, line_no, row, "audio_hash"),
                    storage_ref=_string(path, line_no, row, "storage_ref"),
                    annotation_hash=_optional_string(path, line_no, row, "annotation_hash"),
                    annotator_set=_optional_string(path, line_no, row, "annotator_set"),
                    split=_string(path, line_no, row, "split"),
                    created_at=_string(path, line_no, row, "created_at"),
                    licence=_optional_string(path, line_no, row, "licence"),
                )
            )
        except ValueError as exc:
            raise EvalDataError(path, str(exc), line_no) from exc
    try:
        return DatasetManifest(name=name, version=version, entries=tuple(entries))
    except ValueError as exc:
        raise EvalDataError(path, str(exc), header_line) from exc


def write_manifest(manifest: DatasetManifest, path: Path) -> Path:
    path = Path(path)
    if not isinstance(manifest, DatasetManifest):
        raise EvalDataError(path, "manifest must be a DatasetManifest")
    rows: list[dict[str, Any]] = [
        {"schema": MANIFEST_SCHEMA, "name": manifest.name, "version": manifest.version}
    ]
    rows.extend(asdict(entry) for entry in sorted(manifest.entries, key=lambda e: e.item_id))
    return _write_rows(path, rows)


_RUN_HEADER_FIELDS = {
    "schema",
    "spec_id",
    "spec_hash",
    "candidate",
    "run_id",
    "dataset_hash",
}
_RATING_FIELDS = {"kind", "item_id", "rater_id", "metric", "score", "comment", "rated_at"}
_OBJECTIVE_FIELDS = {"kind", "item_id", "metric", "value"}


def load_run(path: Path, *, spec: EvalSpec, manifest: DatasetManifest) -> EvalRun:
    path = Path(path)
    rows = _read_rows(path)
    header_line, header = rows[0]
    _expect_fields(path, header_line, header, _RUN_HEADER_FIELDS)
    if header["schema"] != RUN_SCHEMA:
        raise EvalDataError(path, f"unsupported schema {header['schema']!r}", header_line)
    spec_id = _string(path, header_line, header, "spec_id")
    if spec_id != spec.id:
        raise EvalDataError(
            path,
            f"spec_id {spec_id!r} does not match supplied spec {spec.id!r}",
            header_line,
        )
    spec_hash = _string(path, header_line, header, "spec_hash")
    if spec_hash != spec.spec_hash:
        raise EvalDataError(
            path,
            f"spec_hash {spec_hash!r} does not match supplied spec {spec.spec_hash!r}",
            header_line,
        )
    candidate = _string(path, header_line, header, "candidate")
    run_id = _string(path, header_line, header, "run_id")
    dataset_hash = _string(path, header_line, header, "dataset_hash")
    expected_hash = manifest.dataset_hash
    if dataset_hash != expected_hash:
        raise EvalDataError(
            path,
            f"dataset_hash {dataset_hash!r} does not match supplied manifest {expected_hash!r}",
            header_line,
        )

    ratings: list[Rating] = []
    objective: list[ObjectiveMeasure] = []
    for line_no, row in rows[1:]:
        kind = row.get("kind")
        if kind == "rating":
            _expect_fields(path, line_no, row, _RATING_FIELDS)
            comment = row["comment"]
            if comment is not None and not isinstance(comment, str):
                raise EvalDataError(path, "comment must be a string or null", line_no)
            try:
                ratings.append(
                    Rating(
                        item_id=_string(path, line_no, row, "item_id"),
                        rater_id=_string(path, line_no, row, "rater_id"),
                        metric=_string(path, line_no, row, "metric"),
                        score=_number(path, line_no, row, "score"),
                        comment=comment,
                        rated_at=_string(path, line_no, row, "rated_at"),
                    )
                )
            except ValueError as exc:
                raise EvalDataError(path, str(exc), line_no) from exc
        elif kind == "objective":
            _expect_fields(path, line_no, row, _OBJECTIVE_FIELDS)
            try:
                objective.append(
                    ObjectiveMeasure(
                        item_id=_string(path, line_no, row, "item_id"),
                        metric=_string(path, line_no, row, "metric"),
                        value=_number(path, line_no, row, "value"),
                    )
                )
            except ValueError as exc:
                raise EvalDataError(path, str(exc), line_no) from exc
        else:
            raise EvalDataError(path, f"unknown record kind {kind!r}", line_no)

    try:
        return EvalRun(
            spec=spec,
            candidate=candidate,
            manifest=manifest,
            run_id=run_id,
            ratings=tuple(ratings),
            objective=tuple(objective),
        )
    except ValueError as exc:
        raise EvalDataError(path, str(exc), header_line) from exc


def write_run(run: EvalRun, path: Path) -> Path:
    path = Path(path)
    if not isinstance(run, EvalRun):
        raise EvalDataError(path, "run must be an EvalRun")
    if any(not isinstance(rating, Rating) for rating in run.ratings):
        raise EvalDataError(path, "run ratings must contain Rating records")
    if any(not isinstance(measure, ObjectiveMeasure) for measure in run.objective):
        raise EvalDataError(path, "run objective must contain ObjectiveMeasure records")
    rows: list[dict[str, Any]] = [
        {
            "schema": RUN_SCHEMA,
            "spec_id": run.spec.id,
            "spec_hash": run.spec.spec_hash,
            "candidate": run.candidate,
            "run_id": run.run_id,
            "dataset_hash": run.manifest.dataset_hash,
        }
    ]
    for rating in sorted(run.ratings, key=_rating_sort_key):
        rows.append({"kind": "rating", **asdict(rating)})
    for measure in sorted(run.objective, key=_objective_sort_key):
        rows.append({"kind": "objective", **asdict(measure)})
    return _write_rows(path, rows)
