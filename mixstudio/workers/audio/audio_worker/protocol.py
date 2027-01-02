"""Worker request protocol plus controlled path and tool validation."""

from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import WorkerError

SCHEMA = "mixstudio/audio-worker/v1"
MAX_PATH_LENGTH = 1024
MAX_SEGMENT_LENGTH = 255
MAX_SOURCE_BYTES = 512 * 1024 * 1024
_DEFAULT_TIMEOUT_MS = 15_000
_MAX_TIMEOUT_MS = 120_000
_ALLOWED_KEYS = frozenset(
    {"schema", "root", "capabilityId", "source", "parameters", "tools", "timeoutMs"}
)
_INVALID_CHARS = re.compile(r'[\\:\x00-\x1f\x7f-\x9f<>?"|*\u2028\u2029]')
_TRAILING = re.compile(r"[. ]$")
_RESERVED = re.compile(
    r"^(con|prn|aux|nul|clock\$|conin\$|conout\$|com[1-9]|lpt[1-9])(?:\.|$)", re.IGNORECASE
)
_TOOL_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


@dataclass(frozen=True, slots=True)
class ToolConfig:
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"


@dataclass(frozen=True, slots=True)
class WorkerRequest:
    root: Path
    capability_id: str
    source: str | None
    parameters: dict[str, Any]
    tools: ToolConfig
    timeout_seconds: float


def validate_relative_path(value: object, label: str) -> str:
    """Validate a project-relative POSIX-style path without touching the filesystem."""
    if not isinstance(value, str) or not value:
        raise WorkerError("PATH_OUT_OF_SCOPE", f"{label} must be a non-empty relative path")
    if len(value) > MAX_PATH_LENGTH:
        raise WorkerError("PATH_OUT_OF_SCOPE", f"{label} is too long")
    if "\x00" in value or "\\" in value:
        raise WorkerError("PATH_OUT_OF_SCOPE", f"{label} contains forbidden characters")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        raise WorkerError("PATH_OUT_OF_SCOPE", f"{label} must be a relative path")
    for segment in value.split("/"):
        if not segment or len(segment) > MAX_SEGMENT_LENGTH:
            raise WorkerError("PATH_OUT_OF_SCOPE", f"{label} has an invalid path segment")
        if segment in {".", ".."}:
            raise WorkerError("PATH_OUT_OF_SCOPE", f"{label} must not contain traversal segments")
        if (
            _TRAILING.search(segment)
            or _INVALID_CHARS.search(segment)
            or _RESERVED.match(segment)
        ):
            raise WorkerError("PATH_OUT_OF_SCOPE", f"{label} has an invalid path segment")
    return value


def _ensure_within(path: Path, root: Path) -> None:
    try:
        common = os.path.commonpath([os.path.normcase(str(path)), os.path.normcase(str(root))])
    except ValueError as exc:
        raise WorkerError("PATH_OUT_OF_SCOPE", "path is outside the project root") from exc
    if common != os.path.normcase(str(root)):
        raise WorkerError("PATH_OUT_OF_SCOPE", "path is outside the project root")


class PathGuard:
    """Resolve relative paths under one bound project root without symlink escapes."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def resolve_source(self, relative: object) -> Path:
        rel = validate_relative_path(relative, "source")
        current = self.root
        segments = rel.split("/")
        for index, segment in enumerate(segments):
            current = current / segment
            try:
                info = os.lstat(current)
            except FileNotFoundError as exc:
                raise WorkerError("NOT_FOUND", f"source not found: {rel}") from exc
            except OSError as exc:
                raise WorkerError(
                    "PATH_OUT_OF_SCOPE", f"source cannot be inspected: {rel}"
                ) from exc
            if stat.S_ISLNK(info.st_mode):
                raise WorkerError("PATH_OUT_OF_SCOPE", f"source must not use symlinks: {rel}")
            if index == len(segments) - 1:
                if not stat.S_ISREG(info.st_mode):
                    raise WorkerError("NOT_FILE", f"source is not a regular file: {rel}")
            elif not stat.S_ISDIR(info.st_mode):
                raise WorkerError("NOT_DIRECTORY", f"source parent is not a directory: {rel}")
        resolved = current.resolve(strict=True)
        _ensure_within(resolved, self.root)
        if resolved.stat().st_size > MAX_SOURCE_BYTES:
            raise WorkerError(
                "LIMIT", f"source exceeds {MAX_SOURCE_BYTES} bytes: {rel}", exit_code=3
            )
        return resolved

    def resolve_output(self, relative: object) -> Path:
        rel = validate_relative_path(relative, "output")
        current = self.root
        segments = rel.split("/")
        for index, segment in enumerate(segments):
            current = current / segment
            if index == len(segments) - 1:
                try:
                    os.lstat(current)
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    raise WorkerError(
                        "PATH_OUT_OF_SCOPE", f"output cannot be inspected: {rel}"
                    ) from exc
                else:
                    raise WorkerError("CONFLICT", f"output already exists: {rel}")
                try:
                    parent = current.parent.resolve(strict=True)
                except OSError as exc:
                    raise WorkerError("NOT_FOUND", f"output parent is missing: {rel}") from exc
                _ensure_within(parent, self.root)
                return current
            try:
                info = os.lstat(current)
            except FileNotFoundError as exc:
                raise WorkerError("NOT_FOUND", f"output parent is missing: {rel}") from exc
            except OSError as exc:
                raise WorkerError(
                    "PATH_OUT_OF_SCOPE", f"output parent cannot be inspected: {rel}"
                ) from exc
            if stat.S_ISLNK(info.st_mode):
                raise WorkerError("PATH_OUT_OF_SCOPE", f"output must not use symlinks: {rel}")
            if not stat.S_ISDIR(info.st_mode):
                raise WorkerError(
                    "NOT_DIRECTORY", f"output parent is not a directory: {rel}"
                )
        raise WorkerError("PATH_OUT_OF_SCOPE", f"output path is invalid: {rel}")


def _validated_tool(value: object, label: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise WorkerError("INVALID_REQUEST", f"{label} must be a bounded tool path")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise WorkerError("INVALID_REQUEST", f"{label} contains control characters")
    if value.startswith("-"):
        raise WorkerError("INVALID_REQUEST", f"{label} must not start with '-'")
    if "/" in value or "\\" in value or ":" in value:
        if not Path(value).is_absolute():
            raise WorkerError(
                "INVALID_REQUEST", f"{label} must be absolute when it contains a path"
            )
        return value
    if not _TOOL_NAME.match(value):
        raise WorkerError("INVALID_REQUEST", f"{label} is not a valid executable name")
    return value


def _validated_tools(value: object) -> ToolConfig:
    if value is None:
        return ToolConfig()
    if not isinstance(value, dict):
        raise WorkerError("INVALID_REQUEST", "tools must be a JSON object")
    unknown = sorted(set(value) - {"ffmpeg", "ffprobe"})
    if unknown:
        raise WorkerError("INVALID_REQUEST", f"unknown tool fields: {', '.join(unknown)}")
    return ToolConfig(
        ffmpeg=_validated_tool(value.get("ffmpeg", "ffmpeg"), "tools.ffmpeg"),
        ffprobe=_validated_tool(value.get("ffprobe", "ffprobe"), "tools.ffprobe"),
    )


def _validated_root(value: object) -> Path:
    if not isinstance(value, str) or not value or len(value) > 4096 or "\x00" in value:
        raise WorkerError("INVALID_REQUEST", "root must be an absolute directory path")
    if not os.path.isabs(value) or value.startswith("//") or value.startswith("\\\\"):
        raise WorkerError("INVALID_REQUEST", "root must be a local absolute path")
    if os.name == "nt" and not _DRIVE.match(value):
        raise WorkerError("INVALID_REQUEST", "root must be a local drive path")
    try:
        path = Path(value).resolve(strict=True)
    except OSError as exc:
        raise WorkerError("NOT_FOUND", "root directory is unavailable") from exc
    if not path.is_dir():
        raise WorkerError("NOT_FOUND", "root must be a directory")
    return path


def parse_request(raw: str) -> WorkerRequest:
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise WorkerError("INVALID_REQUEST", "request is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise WorkerError("INVALID_REQUEST", "request must be a JSON object")
    unknown = sorted(set(payload) - _ALLOWED_KEYS)
    if unknown:
        raise WorkerError("INVALID_REQUEST", f"unknown request fields: {', '.join(unknown)}")
    if payload.get("schema") != SCHEMA:
        raise WorkerError("INVALID_REQUEST", f"schema must be {SCHEMA}")
    capability_id = payload.get("capabilityId")
    if not isinstance(capability_id, str) or not capability_id or len(capability_id) > 128:
        raise WorkerError("INVALID_REQUEST", "capabilityId must be a bounded string")
    root = _validated_root(payload.get("root"))
    source = payload.get("source")
    if source is not None and (not isinstance(source, str) or not source):
        raise WorkerError("INVALID_REQUEST", "source must be a non-empty string")
    parameters = payload.get("parameters", {})
    if not isinstance(parameters, dict):
        raise WorkerError("INVALID_REQUEST", "parameters must be a JSON object")
    tools = _validated_tools(payload.get("tools"))
    timeout_ms = payload.get("timeoutMs", _DEFAULT_TIMEOUT_MS)
    if (
        isinstance(timeout_ms, bool)
        or not isinstance(timeout_ms, int)
        or not 1 <= timeout_ms <= _MAX_TIMEOUT_MS
    ):
        raise WorkerError("INVALID_REQUEST", "timeoutMs must be an integer from 1 to 120000")
    return WorkerRequest(
        root=root,
        capability_id=capability_id,
        source=source,
        parameters=dict(parameters),
        tools=tools,
        timeout_seconds=timeout_ms / 1000.0,
    )
