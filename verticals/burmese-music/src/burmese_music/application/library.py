"""Deep application module for the intranet Burmese music library.

The API and worker both use this seam.  It owns identifiers, idempotency,
source-path confinement, version creation, media metadata analysis, and the
job state transitions.  Routers never manipulate persistence rows directly.

The service intentionally makes no subjective quality or rights claim.  A
metadata analysis says only what the local decoder observed; native-speaker
QC, synthetic voice, provider calls, and performer authorization remain
explicitly unavailable until their human evidence gates are accepted.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import uuid
from collections.abc import AsyncIterable, Callable, Iterable, Mapping, Sequence
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote, urlsplit

from adapters.storage import (
    PRIMARY,
    CleanupApproval,
    FilesystemObjectStore,
    ManagedObjectStore,
    ObjectStore,
    OrphanInventory,
    OrphanObject,
    approve_inventory,
    asset_key,
    cleanup_orphans,
)
from adapters.storage import (
    ObjectStoreError as StorageError,
)
from adapters.storage import inventory_orphans as build_orphan_inventory

from .ports.jobs import JobProgressSink

SUPPORTED_MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
}
MAX_UPLOAD_SIZE = 2 * 1024 * 1024 * 1024


def _media_tool(name: str) -> str:
    """Resolve ffmpeg tools for native and WSL developer environments."""

    configured = os.environ.get(f"AUDIO_PLATFORM_{name.upper()}")
    if configured:
        return configured
    selected = shutil.which(name)
    if selected:
        return selected
    for candidate in (
        Path("/mnt/d/Application/ffmpeg/bin") / f"{name}.exe",
        Path("D:/Application/ffmpeg/bin") / f"{name}.exe",
    ):
        if candidate.is_file():
            return str(candidate)
    return name


JOB_STATES = {"created", "queued", "running", "succeeded", "failed", "cancelled"}


# Error taxonomy lives in ``.errors``; these re-exports keep the historical
# import path working while new code references the taxonomy module directly.
from .errors import (  # noqa: E402
    ApplicationConflict,
    CapabilityUnavailable,
    NotFound,
)


@dataclass(frozen=True, slots=True)
class PageResult:
    items: tuple[Mapping[str, Any], ...]
    next_cursor: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"items": [dict(item) for item in self.items], "next_cursor": self.next_cursor}


def utc_now() -> datetime:
    return datetime.now(UTC)


def timestamp(value: datetime | None = None) -> str:
    return (value or utc_now()).astimezone(UTC).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def _jsonable(value: Any) -> Any:
    """Convert parameters to a deterministic JSON-compatible value."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Mapping):
        return {
            str(key): _jsonable(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    raise ValueError(f"value of type {type(value).__name__} is not JSON compatible")


def canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(_jsonable(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _safe_child(root: Path, relative: str) -> Path:
    root = root.resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ApplicationConflict(
            "path is outside the configured source root", code="invalid_request"
        ) from exc
    return candidate


def _file_uri_path(uri: str) -> Path | None:
    """Convert a provider-local ``file://`` URI without accepting remote paths."""

    parsed = urlsplit(uri)
    if parsed.scheme != "file" or parsed.netloc not in {"", "localhost"}:
        return None
    value = unquote(parsed.path)
    # ``Path.as_uri`` on Windows emits ``file:///C:/...``; remove that URI
    # leading slash before constructing the native path.
    if len(value) >= 3 and value[0] == "/" and value[2] == ":":
        value = value[1:]
    return Path(value)


def _is_relative_to(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return False
    return True


def probe_media(path: Path) -> dict[str, Any]:
    """Read factual media metadata through ffprobe when it is installed.

    A missing decoder is represented as an unavailable observation, not as a
    guessed duration or sample rate.  The file size and hash are always local
    facts and are recorded separately by the scanner.
    """
    result: dict[str, Any] = {"metadata_status": "unavailable"}
    try:
        completed = subprocess.run(
            [
                _media_tool("ffprobe"),
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_name,sample_rate,channels,bit_rate,duration,nb_frames",
                "-of",
                "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return result
    if completed.returncode != 0:
        return result
    try:
        streams = json.loads(completed.stdout).get("streams", [])
    except (TypeError, json.JSONDecodeError):
        return result
    if not streams or not isinstance(streams[0], Mapping):
        return result
    stream = streams[0]
    result["metadata_status"] = "observed"
    result["codec"] = stream.get("codec_name")
    result["sample_rate_hz"] = _int_or_none(stream.get("sample_rate"))
    result["channels"] = _int_or_none(stream.get("channels"))
    result["bitrate_bps"] = _int_or_none(stream.get("bit_rate"))
    result["duration_seconds"] = _float_or_none(stream.get("duration"))
    result["frame_count"] = _int_or_none(stream.get("nb_frames"))
    return result


def _int_or_none(value: Any) -> int | None:
    try:
        if value is None or value == "N/A":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "N/A":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _extension_for_media_type(media_type: object) -> str:
    if not isinstance(media_type, str):
        return ".audio"
    return {
        "audio/wav": ".wav",
        "audio/mpeg": ".mp3",
        "audio/flac": ".flac",
        "audio/mp4": ".m4a",
        "audio/ogg": ".ogg",
        "audio/opus": ".opus",
    }.get(media_type, ".audio")


def _parse_orphan_inventory(value: Mapping[str, Any]) -> OrphanInventory:
    if not isinstance(value, Mapping):
        raise ValueError("orphan inventory must be an object")
    if value.get("schema") != "audio-platform.orphan-inventory/v1":
        raise ValueError("orphan inventory schema is unsupported")
    raw_candidates = value.get("candidates")
    if not isinstance(raw_candidates, list):
        raise ValueError("orphan inventory candidates must be a list")
    candidates: list[OrphanObject] = []
    for raw in raw_candidates:
        if not isinstance(raw, Mapping):
            raise ValueError("orphan inventory candidate must be an object")
        fields = ("bucket", "key", "object_uri", "content_hash", "size_bytes", "created_at")
        if any(
            not isinstance(raw.get(field), str) or not str(raw[field])
            for field in fields
            if field != "size_bytes"
        ):
            raise ValueError("orphan inventory candidate has invalid fields")
        size = raw.get("size_bytes")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError("orphan inventory candidate size_bytes is invalid")
        content_hash = str(raw["content_hash"])
        if len(content_hash) != 64 or any(char not in "0123456789abcdef" for char in content_hash):
            raise ValueError("orphan inventory candidate content_hash is invalid")
        candidates.append(
            OrphanObject(
                bucket=str(raw["bucket"]),
                key=str(raw["key"]),
                object_uri=str(raw["object_uri"]),
                content_hash=content_hash,
                size_bytes=size,
                created_at=str(raw["created_at"]),
            )
        )
    created_at = value.get("created_at")
    grace = value.get("grace_period_seconds")
    inventory_hash = value.get("inventory_sha256")
    if (
        not isinstance(created_at, str)
        or not created_at
        or isinstance(grace, bool)
        or not isinstance(grace, int)
        or grace <= 0
        or not isinstance(inventory_hash, str)
        or len(inventory_hash) != 64
        or any(char not in "0123456789abcdef" for char in inventory_hash)
    ):
        raise ValueError("orphan inventory metadata is invalid")
    canonical = json.dumps(
        [item.as_dict() for item in sorted(candidates, key=lambda item: item.identity())],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    observed_hash = hashlib.sha256(canonical).hexdigest()
    if observed_hash != inventory_hash:
        raise ApplicationConflict(
            "orphan inventory hash does not match candidates", code="content_conflict"
        )
    return OrphanInventory(
        created_at=created_at,
        grace_period_seconds=grace,
        candidates=tuple(sorted(candidates, key=lambda item: item.identity())),
        inventory_sha256=inventory_hash,
    )


def _parse_cleanup_approval(value: Mapping[str, Any]) -> CleanupApproval:
    if not isinstance(value, Mapping):
        raise ValueError("cleanup approval must be an object")
    required = ("approval_id", "inventory_sha256", "approved_at", "expires_at", "approved_by")
    if any(not isinstance(value.get(field), str) or not str(value[field]) for field in required):
        raise ValueError("cleanup approval metadata is invalid")
    inventory_hash = str(value["inventory_sha256"])
    if len(inventory_hash) != 64 or any(char not in "0123456789abcdef" for char in inventory_hash):
        raise ValueError("cleanup approval inventory hash is invalid")
    raw_candidates = value.get("candidate_set")
    if not isinstance(raw_candidates, list):
        raise ValueError("cleanup approval candidate_set must be a list")
    candidate_set: list[tuple[str, str, str]] = []
    for raw in raw_candidates:
        if (
            not isinstance(raw, list)
            or len(raw) != 3
            or any(not isinstance(item, str) or not item for item in raw)
        ):
            raise ValueError("cleanup approval candidate_set contains an invalid entry")
        candidate_set.append((raw[0], raw[1], raw[2]))
    return CleanupApproval(
        approval_id=str(value["approval_id"]),
        inventory_sha256=inventory_hash,
        approved_at=str(value["approved_at"]),
        expires_at=str(value["expires_at"]),
        approved_by=str(value["approved_by"]),
        candidate_set=tuple(candidate_set),
    )


class LibraryService:
    """Application commands and queries shared by API and worker adapters."""

    def __init__(
        self,
        repository: Any,
        *,
        data_dir: Path,
        source_root: Path,
        human_gates_enabled: bool = False,
        object_store: ObjectStore | None = None,
        progress_sink: JobProgressSink | None = None,
    ) -> None:
        self.repository = repository
        self.data_dir = data_dir.resolve()
        self.source_root = source_root.resolve()
        self.human_gates_enabled = human_gates_enabled
        self.progress_sink = progress_sink
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.object_store = object_store or FilesystemObjectStore(self.data_dir / "objects")

    def _transaction(self) -> Any:
        """Open the repository's command transaction when one is available."""

        factory = getattr(self.repository, "unit_of_work", None)
        return factory() if callable(factory) else nullcontext()

    def execute_with_audit(
        self,
        operation: Callable[[LibraryService], Any],
        *,
        operator_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        correlation_id: str | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> Any:
        """Run a database-backed command and its audit row atomically.

        Routers use this seam for commands whose work is database-only.  A
        storage command must keep provider I/O outside this boundary and can
        persist its audit row in its own application method instead.
        """

        with self._transaction() as transaction:
            result = operation(self)
            resolved_resource_id = resource_id
            if resolved_resource_id is None and isinstance(result, Mapping):
                candidate = result.get("id") or result.get("job_id")
                if isinstance(candidate, str):
                    resolved_resource_id = candidate
            if not resolved_resource_id:
                raise ValueError("resource_id is required for an audited command")
            self.repository.add_audit(
                operator_id=operator_id,
                action=action,
                resource_type=resource_type,
                resource_id=resolved_resource_id,
                correlation_id=correlation_id,
                details=dict(details or {}),
            )
            commit = getattr(transaction, "commit", None)
            if callable(commit):
                commit()
            return result

    def _run_db_with_audit(
        self,
        operation: Callable[[], Any],
        *,
        operator_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str,
        correlation_id: str | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> tuple[Any, Mapping[str, Any]]:
        """Commit one repository mutation and its audit row as one command.

        Object-store operations deliberately happen before this helper.  If a
        provider call succeeds but the database transaction fails, the object
        is left for the normal orphan inventory rather than pretending that a
        route-level audit write made the command durable.
        """

        with self._transaction() as transaction:
            result = operation()
            audit_row = self.repository.add_audit(
                operator_id=operator_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                correlation_id=correlation_id,
                details=dict(details or {}),
            )
            commit = getattr(transaction, "commit", None)
            if callable(commit):
                commit()
            return result, cast(Mapping[str, Any], audit_row or {})

    # -- songs and source ingestion -------------------------------------

    def create_song(
        self, title: str, operator_id: str, idempotency_key: str | None = None
    ) -> Mapping[str, Any]:
        title = title.strip()
        if not title or len(title) > 300:
            raise ValueError("title must be 1 through 300 characters")
        if idempotency_key:
            digest = hashlib.sha256(
                f"create-song:{operator_id}:{idempotency_key}".encode()
            ).hexdigest()[:32]
            song_id = f"song_{digest}"
            existing = self.repository.get_song(song_id)
            if existing is not None:
                if existing.get("title") != title or existing.get("created_by") != operator_id:
                    raise ApplicationConflict(
                        "idempotency key was already used with different song content",
                        code="idempotency_conflict",
                    )
                return existing
            return self.repository.create_song(title, operator_id, song_id=song_id)
        return self.repository.create_song(title, operator_id)

    def list_songs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        query: str | None = None,
        status: str | None = None,
    ) -> PageResult:
        items, next_cursor = self.repository.list_songs(
            limit=limit, cursor=cursor, query=query, status=status
        )
        return PageResult(tuple(items), next_cursor)

    def get_song(self, song_id: str) -> Mapping[str, Any]:
        song = self.repository.get_song(song_id)
        if song is None:
            raise NotFound("song was not found")
        return song

    def scan_source(self, root: Path | None = None, *, operator_id: str) -> dict[str, Any]:
        """Synchronously scan an authorized read-only source directory.

        The API normally invokes this from a background job.  It is kept as a
        synchronous command so the worker and deterministic tests can reuse
        exactly the same path checks and import semantics.
        """
        source = (root or self.source_root).resolve()
        try:
            source.relative_to(self.source_root)
        except ValueError as exc:
            raise ApplicationConflict(
                "scan root is outside the authorized music directory", code="forbidden"
            ) from exc
        if not source.is_dir():
            raise NotFound("authorized music directory does not exist")
        imported: list[Mapping[str, Any]] = []
        for path in sorted(source.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_MEDIA_TYPES:
                continue
            imported.append(self.import_source_file(path, operator_id=operator_id))
        return {
            "scanned": len(imported),
            "songs": [str(item["song"]["id"]) for item in imported],
        }

    def import_source_file(self, path: Path, *, operator_id: str) -> Mapping[str, Any]:
        path = path.resolve()
        try:
            relative = path.relative_to(self.source_root)
        except ValueError as exc:
            raise ApplicationConflict(
                "source file is outside the authorized music directory", code="forbidden"
            ) from exc
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_MEDIA_TYPES:
            raise ValueError("source file must be a supported audio file")
        content_hash = sha256_file(path)
        metadata = probe_media(path)
        relative_text = relative.as_posix()
        song_id = "song_" + hashlib.sha256(relative_text.encode("utf-8")).hexdigest()[:24]
        existing = self.repository.get_song(song_id)
        if existing is None:
            song = self.repository.create_song(
                path.stem,
                operator_id,
                song_id=song_id,
                source_root=str(self.source_root),
                relative_path=relative_text,
                size_bytes=path.stat().st_size,
                content_hash=content_hash,
                media_type=SUPPORTED_MEDIA_TYPES[path.suffix.lower()],
                media_metadata=metadata,
            )
        else:
            song = existing
        asset_id = "asset_" + content_hash[:32]
        asset = self.repository.get_asset(asset_id)
        if asset is None:
            media_type = SUPPORTED_MEDIA_TYPES[path.suffix.lower()]
            put_file = getattr(self.object_store, "put_file", None)
            if callable(put_file):
                object_uri = put_file(
                    PRIMARY.name,
                    asset_key(content_hash),
                    path,
                    media_type=media_type,
                )
            else:
                # Compatibility for legacy test doubles that only implement
                # the byte-oriented protocol.  Production adapters all expose
                # ``put_file`` so a source import remains streaming.
                object_uri = self.object_store.put(
                    PRIMARY.name,
                    asset_key(content_hash),
                    path.read_bytes(),
                    media_type=media_type,
                )
            asset = self.repository.create_asset(
                asset_id=asset_id,
                kind="audio.source",
                object_uri=object_uri,
                content_hash=content_hash,
                size_bytes=path.stat().st_size,
                media_type=media_type,
                sample_rate_hz=metadata.get("sample_rate_hz"),
                frame_count=metadata.get("frame_count"),
                source_path=str(path),
                metadata=metadata,
                operator_id=operator_id,
            )
        version = self.repository.get_version_for_asset(song["id"], asset_id)
        if version is None:
            version = self.repository.create_version(
                song_id=song["id"], asset_id=asset_id, role="audio.source", operator_id=operator_id
            )
        if song.get("active_version_id") is None:
            song = self.repository.select_version(
                song["id"], version["id"], expected_revision=song["revision"]
            )
        return {"song": song, "asset": asset, "version": version}

    # -- upload and assets ----------------------------------------------

    def create_upload_session(
        self,
        *,
        song_id: str,
        filename: str,
        media_type: str,
        size_bytes: int,
        content_hash: str,
        multipart: bool,
        operator_id: str,
        correlation_id: str,
        idempotency_key: str | None = None,
    ) -> Mapping[str, Any]:
        """Delegate to the carved create-session ingestion handler."""
        from .ingestion import create_upload_session

        return create_upload_session(
            self,
            song_id=song_id,
            filename=filename,
            media_type=media_type,
            size_bytes=size_bytes,
            content_hash=content_hash,
            multipart=multipart,
            operator_id=operator_id,
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
        )

    def write_upload(
        self,
        upload_id: str,
        body: bytes,
        token: str,
        *,
        operator_id: str | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Delegate to the carved single-upload ingestion handler."""
        from .ingestion import write_upload

        return write_upload(
            self,
            upload_id,
            body,
            token,
            operator_id=operator_id,
            correlation_id=correlation_id,
        )

    async def write_upload_stream(
        self,
        upload_id: str,
        chunks: AsyncIterable[bytes],
        token: str,
        *,
        operator_id: str | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Delegate to the carved streaming upload ingestion handler."""
        from .ingestion import write_upload_stream

        return await write_upload_stream(
            self,
            upload_id,
            chunks,
            token,
            operator_id=operator_id,
            correlation_id=correlation_id,
        )

    def write_upload_part(
        self,
        upload_id: str,
        part_number: int,
        body: bytes,
        token: str,
        *,
        operator_id: str | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Delegate to the carved multipart-part ingestion handler."""
        from .ingestion import write_upload_part

        return write_upload_part(
            self,
            upload_id,
            part_number,
            body,
            token,
            operator_id=operator_id,
            correlation_id=correlation_id,
        )

    async def write_upload_part_stream(
        self,
        upload_id: str,
        part_number: int,
        chunks: AsyncIterable[bytes],
        token: str,
        *,
        operator_id: str | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Delegate to the carved streaming part handler."""
        from .ingestion import write_upload_part_stream

        return await write_upload_part_stream(
            self,
            upload_id,
            part_number,
            chunks,
            token,
            operator_id=operator_id,
            correlation_id=correlation_id,
        )

    def import_upload(
        self,
        *,
        upload_id: str,
        completed_parts: Sequence[Mapping[str, Any]],
        operator_id: str,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Delegate to the carved import-completed-upload handler."""
        from .ingestion import import_upload

        return import_upload(
            self,
            upload_id=upload_id,
            completed_parts=completed_parts,
            operator_id=operator_id,
            correlation_id=correlation_id,
        )

    def request_canonicalization(
        self,
        *,
        song_id: str,
        input_version_id: str,
        operator_id: str,
        idempotency_key: str,
        correlation_id: str,
    ) -> Mapping[str, Any]:
        """Queue deterministic local conversion onto the platform timeline.

        Canonicalization is deliberately a separate job from import: imports
        preserve the authorized source and its provenance, while this command
        creates one immutable derived version after ffmpeg has produced a
        48 kHz PCM WAV.  No provider or subjective quality claim is involved.
        """
        version = self.get_version(input_version_id)
        if version["song_id"] != song_id:
            raise NotFound("version was not found")
        return self.repository.create_job(
            kind="audio.canonicalize",
            queue="cpu-long",
            payload={
                "song_id": song_id,
                "input_version_id": input_version_id,
                "spec_version": "canonical_v1",
                "sample_rate_hz": 48_000,
                "sample_format": "pcm_s24le",
            },
            requested_by=operator_id,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            max_attempts=2,
        )

    def run_canonicalization(self, job_id: str) -> Mapping[str, Any]:
        job = cast(Mapping[str, Any] | None, self.repository.get_job(job_id))
        if job is None:
            raise NotFound("job was not found")
        if job["state"] in {"cancelled", "succeeded"}:
            return job
        claim = getattr(self.repository, "claim_job", None)
        if callable(claim):
            try:
                claimed = cast(Mapping[str, Any] | None, claim(job_id))
            except (KeyError, RuntimeError) as exc:
                raise ApplicationConflict(
                    "job could not be claimed", code="state_conflict"
                ) from exc
            if claimed is None:
                return self.repository.get_job(job_id) or job
            job = claimed
        else:
            job = cast(
                Mapping[str, Any],
                self.repository.update_job(
                    job_id,
                    state="running",
                    attempt_count=job["attempt_count"] + 1,
                    progress=5,
                    started_at=timestamp(),
                    heartbeat_at=timestamp(),
                ),
            )
        self._project_job_progress(job_id, job)
        if job.get("cancel_requested"):
            cancelled = self.repository.update_job(
                job_id,
                state="cancelled",
                progress=100,
                error_code="cancelled",
                error_message="job was cancelled before execution",
                finished_at=timestamp(),
            )
            self._project_job_progress(job_id, cancelled)
            return cancelled
        try:
            payload = job["payload"]
            input_version = self.get_version(payload["input_version_id"])
            links = input_version.get("asset_links", [])
            if not links:
                raise ApplicationConflict("version has no assets", code="content_conflict")
            source_asset = links[0]["asset"]
            source_path = self._materialize_asset(source_asset)
            canonical_dir = self.data_dir / "canonical"
            canonical_dir.mkdir(parents=True, exist_ok=True)
            temp_output = canonical_dir / f"{job_id}.wav"
            completed = subprocess.run(
                [
                    _media_tool("ffmpeg"),
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(source_path),
                    "-map_metadata",
                    "-1",
                    "-ar",
                    "48000",
                    "-c:a",
                    "pcm_s24le",
                    str(temp_output),
                ],
                capture_output=True,
                check=False,
                timeout=300,
            )
            if completed.returncode != 0 or not temp_output.is_file():
                detail = completed.stderr.decode("utf-8", errors="replace").strip()
                raise CapabilityUnavailable(
                    "ffmpeg could not produce canonical audio"
                    + (f": {detail[:200]}" if detail else "")
                )
            updated = self.repository.update_job(job_id, progress=70, heartbeat_at=timestamp())
            self._project_job_progress(job_id, updated)
            output_metadata = probe_media(temp_output)
            if output_metadata.get("sample_rate_hz") != 48_000:
                raise ApplicationConflict(
                    "canonical output did not observe the 48 kHz sample rate",
                    code="content_conflict",
                )
            output_hash = sha256_file(temp_output)
            output_size = temp_output.stat().st_size
            object_uri = self.object_store.put(
                PRIMARY.name,
                asset_key(output_hash),
                temp_output.read_bytes(),
                media_type="audio/wav",
            )
            asset_id = f"asset_{output_hash[:32]}"
            output_asset = self.repository.get_asset(asset_id)
            if output_asset is None:
                output_asset = self.repository.create_asset(
                    asset_id=asset_id,
                    kind="audio.canonical",
                    object_uri=object_uri,
                    content_hash=output_hash,
                    size_bytes=output_size,
                    media_type="audio/wav",
                    sample_rate_hz=output_metadata.get("sample_rate_hz"),
                    frame_count=output_metadata.get("frame_count"),
                    source_path=str(temp_output),
                    metadata={
                        **output_metadata,
                        "canonical_spec": {
                            "version": "canonical_v1",
                            "sample_rate_hz": 48_000,
                            "sample_format": "pcm_s24le",
                            "decoder": "ffmpeg",
                        },
                    },
                    operator_id=job["requested_by"],
                )
            output_version = self.repository.get_version_for_asset(
                input_version["song_id"], asset_id
            )
            if output_version is None:
                output_version = self.repository.create_version(
                    song_id=input_version["song_id"],
                    asset_id=asset_id,
                    role="audio.canonical",
                    operator_id=job["requested_by"],
                )
            operation_id = f"operation_{job_id}"
            operation = self.repository.get_operation(operation_id)
            if operation is None:
                operation = self.repository.create_operation(
                    operation_id=operation_id,
                    operation_type="audio.canonicalize",
                    output_version_id=output_version["id"],
                    input_version_ids_by_role={"source": input_version["id"]},
                    parameters={
                        "spec_version": "canonical_v1",
                        "sample_rate_hz": 48_000,
                        "sample_format": "pcm_s24le",
                    },
                    execution_record_id=job_id,
                )
            self.repository.create_activity(
                song_id=input_version["song_id"],
                kind="canonicalization.completed",
                actor_id=job["requested_by"],
                operation_id=operation["id"],
                details={
                    "job_id": job_id,
                    "input_version_id": input_version["id"],
                    "output_version_id": output_version["id"],
                    "asset_id": asset_id,
                    "content_hash": output_hash,
                },
            )
            result = {
                "input_version_id": input_version["id"],
                "output_version_id": output_version["id"],
                "operation_id": operation["id"],
                "asset_id": asset_id,
                "content_hash": output_hash,
                "sample_rate_hz": 48_000,
                "size_bytes": output_size,
            }
            return self._finish_job(
                job_id,
                next_state="succeeded",
                result=result,
                progress=100,
                error=None,
                finished_at=timestamp(),
                heartbeat_at=timestamp(),
            )
        except CapabilityUnavailable as exc:
            return self._finish_job(
                job_id,
                next_state="failed",
                progress=100,
                error_code=exc.code,
                error_message=str(exc),
                finished_at=timestamp(),
            )
        except Exception as exc:
            return self._finish_job(
                job_id,
                next_state="failed",
                progress=100,
                error_code="handler_failed",
                error_message=str(exc),
                finished_at=timestamp(),
            )

    def _finish_job(self, job_id: str, *, next_state: str, **values: Any) -> Mapping[str, Any]:
        """Commit a terminal state without allowing a cancelled job to win."""
        from .jobs import finish_job

        return finish_job(self, job_id, next_state=next_state, **values)

    def _project_job_progress(self, job_id: str, job: Mapping[str, Any]) -> None:
        """Best-effort progress projection; durable database state always wins."""
        from .jobs import project_job_progress

        project_job_progress(self, job_id, job)

    def run_library_scan(self, job_id: str) -> Mapping[str, Any]:
        """Execute a persisted library scan through the same claim boundary as analysis."""

        job = cast(Mapping[str, Any] | None, self.repository.get_job(job_id))
        if job is None:
            raise NotFound("job was not found")
        if job.get("state") in {"succeeded", "cancelled", "failed"}:
            return job
        claim = getattr(self.repository, "claim_job", None)
        if not callable(claim):
            raise CapabilityUnavailable("job claim adapter is unavailable")
        claimed = cast(Mapping[str, Any] | None, claim(job_id))
        if claimed is None:
            return self.repository.get_job(job_id) or job
        job = claimed
        self._project_job_progress(job_id, job)
        if job.get("cancel_requested"):
            return self._finish_job(
                job_id,
                next_state="cancelled",
                progress=100,
                error_code="cancelled",
                error_message="job was cancelled before execution",
                finished_at=timestamp(),
            )
        try:
            result = self.scan_source(operator_id=str(job["requested_by"]))
            return self._finish_job(
                job_id,
                next_state="succeeded",
                result=result,
                progress=100,
                error=None,
                finished_at=timestamp(),
                heartbeat_at=timestamp(),
            )
        except CapabilityUnavailable as exc:
            return self._finish_job(
                job_id,
                next_state="failed",
                progress=100,
                error_code=exc.code,
                error_message=str(exc),
                finished_at=timestamp(),
            )
        except Exception as exc:
            return self._finish_job(
                job_id,
                next_state="failed",
                progress=100,
                error_code="handler_failed",
                error_message=str(exc),
                finished_at=timestamp(),
            )

    def run_generation(self, job_id: str) -> Mapping[str, Any]:
        """Run a provider generation job through the carved generation handler."""
        from .generation import run_generation

        return run_generation(self, job_id)

    def fail_job(self, job_id: str, *, code: str, message: str) -> Mapping[str, Any]:
        """Record a worker failure without bypassing the durable claim transition."""
        from .jobs import fail_job

        return fail_job(self, job_id, code=code, message=message)

    def _materialize_asset(self, asset: Mapping[str, Any]) -> Path:
        source_path = asset.get("source_path")
        if isinstance(source_path, str):
            trusted_path = self._trusted_source_path(asset)
            if trusted_path is not None:
                return trusted_path
        object_uri = asset.get("object_uri")
        if not isinstance(object_uri, str):
            raise CapabilityUnavailable("asset source is unavailable")
        parsed = urlsplit(object_uri)
        if parsed.scheme not in {"filesystem", "s3"} or not parsed.netloc or not parsed.path:
            raise CapabilityUnavailable("asset object URI is not readable by this worker")
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        try:
            data = self.object_store.get(bucket, key)
        except Exception as exc:
            raise CapabilityUnavailable("asset object bytes are unavailable") from exc
        expected_hash = asset.get("content_hash")
        if isinstance(expected_hash, str) and hashlib.sha256(data).hexdigest() != expected_hash:
            raise ApplicationConflict(
                "asset object failed its integrity check", code="content_conflict"
            )
        expected_size = asset.get("size_bytes")
        if isinstance(expected_size, int) and len(data) != expected_size:
            raise ApplicationConflict("asset object size changed", code="content_conflict")
        suffix = _extension_for_media_type(asset.get("media_type"))
        cache_path = self.data_dir / "cache" / f"{asset.get('content_hash', 'asset')}{suffix}"
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        if not cache_path.exists():
            cache_path.write_bytes(data)
        return cache_path

    def _trusted_source_path(self, asset: Mapping[str, Any]) -> Path | None:
        """Return a local source only when it stays inside an approved root.

        Source paths are legacy metadata and are never trusted merely because
        a database row contains them.  A worker may read the configured
        library or its own data directory, and the bytes must still match the
        immutable asset hash before they are used.
        """

        value = asset.get("source_path")
        if not isinstance(value, str) or not value:
            return None
        candidate = Path(value).expanduser().resolve()
        allowed = (self.source_root, self.data_dir)
        if not any(_is_relative_to(candidate, root) for root in allowed):
            raise ApplicationConflict(
                "asset source path is outside an approved local root", code="forbidden"
            )
        if not candidate.is_file():
            return None
        expected_hash = asset.get("content_hash")
        if isinstance(expected_hash, str) and sha256_file(candidate) != expected_hash:
            raise ApplicationConflict(
                "asset source failed its integrity check", code="content_conflict"
            )
        expected_size = asset.get("size_bytes")
        if isinstance(expected_size, int) and candidate.stat().st_size != expected_size:
            raise ApplicationConflict("asset source size changed", code="content_conflict")
        return candidate

    def local_asset_path(self, asset_id: str) -> Path | None:
        """Return a verified local path suitable for a streaming response."""

        asset = self.get_asset(asset_id)
        return self._trusted_source_path(asset)

    def get_asset(self, asset_id: str) -> Mapping[str, Any]:
        asset = self.repository.get_asset(asset_id)
        if asset is None:
            raise NotFound("asset was not found")
        return asset

    def read_asset_range(self, asset_id: str, start: int, end: int) -> bytes:
        """Read a half-open byte range from an asset without exposing its key."""
        if start < 0 or end <= start:
            raise ValueError("asset byte range must be non-empty and ordered")
        asset = self.get_asset(asset_id)
        object_uri = asset.get("object_uri")
        if isinstance(object_uri, str):
            parsed = urlsplit(object_uri)
            if parsed.scheme in {"filesystem", "s3"} and parsed.netloc and parsed.path:
                try:
                    from adapters.storage import ByteRange

                    return self.object_store.get_range(
                        parsed.netloc,
                        parsed.path.lstrip("/"),
                        ByteRange(start, end),
                    )
                except Exception as exc:
                    if isinstance(exc, (ValueError, ApplicationConflict)):
                        raise
                    # Fall through to a preserved source path for legacy
                    # imports whose object store is not reachable.
        path = self._trusted_source_path(asset)
        if path is None:
            raise NotFound("asset source was not found")
        size = path.stat().st_size
        if end > size:
            raise ValueError("asset byte range extends beyond the object")
        with path.open("rb") as handle:
            handle.seek(start)
            data = handle.read(end - start)
        if len(data) != end - start:
            raise ApplicationConflict("asset changed while reading the requested range")
        return data

    def iter_asset_bytes(self, asset_id: str) -> Iterable[bytes]:
        """Stream an asset through the adapter without exposing its object key."""

        asset = self.get_asset(asset_id)
        object_uri = asset.get("object_uri")
        if isinstance(object_uri, str):
            parsed = urlsplit(object_uri)
            if parsed.scheme in {"filesystem", "s3"} and parsed.netloc and parsed.path:
                iterator = getattr(self.object_store, "iter_bytes", None)
                if callable(iterator):
                    return cast(Iterable[bytes], iterator(parsed.netloc, parsed.path.lstrip("/")))
        path = self._trusted_source_path(asset)
        if path is None:
            raise NotFound("asset source was not found")

        def chunks() -> Iterable[bytes]:
            with path.open("rb") as handle:
                while chunk := handle.read(1024 * 1024):
                    yield chunk

        return chunks()

    def analysis_for_asset(self, asset_id: str) -> Mapping[str, Any]:
        self.get_asset(asset_id)
        rows = self.repository.list_analysis_artifacts_for_asset(asset_id)
        items: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            result = row.get("result")
            if result is None:
                payload_uri = row.get("payload_uri")
                if isinstance(payload_uri, str):
                    parsed = urlsplit(payload_uri)
                    if parsed.scheme in {"filesystem", "s3"} and parsed.netloc and parsed.path:
                        try:
                            payload = self.object_store.get(parsed.netloc, parsed.path.lstrip("/"))
                            result = json.loads(payload.decode("utf-8"))
                        except (StorageError, OSError, ValueError, json.JSONDecodeError):
                            result = None
            item["result"] = result
            items.append(item)
        return {"asset_id": asset_id, "items": items}

    def waveform(self, asset_id: str, max_points: int = 2000) -> Mapping[str, Any]:
        if not 32 <= max_points <= 4000:
            raise ValueError("max_points must be between 32 and 4000")
        asset = self.get_asset(asset_id)
        content_hash = asset.get("content_hash")
        if not isinstance(content_hash, str):
            raise ApplicationConflict("asset content hash is missing", code="content_conflict")
        profile_hash = hashlib.sha256(
            canonical_json(
                {
                    "schema": "waveform.v1",
                    "asset_hash": content_hash,
                    "max_points": max_points,
                }
            ).encode("utf-8")
        ).hexdigest()
        cache_key = f"waveform/sha256/{profile_hash[:2]}/{profile_hash}"
        if self.object_store.exists("artifacts", cache_key):
            try:
                cached = json.loads(self.object_store.get("artifacts", cache_key).decode("utf-8"))
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                raise ApplicationConflict(
                    "cached waveform artifact is unreadable", code="content_conflict"
                ) from exc
            return self._validate_waveform(cached, asset_id, max_points)
        path = self._materialize_asset(asset)
        # Decode a small mono PCM stream.  If ffmpeg is unavailable, report a
        # truthful capability error instead of drawing a fake waveform.
        try:
            completed = subprocess.run(
                [
                    _media_tool("ffmpeg"),
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-ac",
                    "1",
                    "-ar",
                    "8000",
                    "-f",
                    "s16le",
                    "-",
                ],
                capture_output=True,
                check=False,
                timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CapabilityUnavailable("audio decoder is unavailable") from exc
        if completed.returncode != 0 or not completed.stdout:
            raise CapabilityUnavailable("audio decoder could not read the asset")
        raw = completed.stdout
        sample_count = len(raw) // 2
        stride = max(1, sample_count // max_points)
        minima: list[float] = []
        maxima: list[float] = []
        import struct

        samples = struct.unpack(f"<{sample_count}h", raw[: sample_count * 2])
        for start in range(0, sample_count, stride):
            window = samples[start : start + stride]
            if not window:
                break
            minima.append(min(window) / 32768.0)
            maxima.append(max(window) / 32768.0)
            if len(minima) >= max_points:
                break
        observed_rate = asset.get("sample_rate_hz") or 8000
        result = {
            "asset_id": asset_id,
            "sample_rate_hz": int(observed_rate),
            "frame_stride": int(stride),
            "min": minima,
            "max": maxima,
        }
        artifact_bytes = canonical_json(result).encode("utf-8")
        try:
            self.object_store.put(
                "artifacts",
                cache_key,
                artifact_bytes,
                media_type="application/json",
            )
        except Exception as exc:
            # A cache write must never hide an otherwise valid observation;
            # object-store availability is reported separately by health.
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
        return result

    @staticmethod
    def _validate_waveform(value: object, asset_id: str, max_points: int) -> Mapping[str, Any]:
        if not isinstance(value, Mapping):
            raise ApplicationConflict("cached waveform artifact has invalid shape")
        if value.get("asset_id") != asset_id:
            raise ApplicationConflict("cached waveform asset identity does not match")
        minimum = value.get("min")
        maximum = value.get("max")
        if (
            not isinstance(minimum, list)
            or not isinstance(maximum, list)
            or len(minimum) != len(maximum)
            or len(minimum) > max_points
            or not all(isinstance(item, (int, float)) for item in minimum + maximum)
        ):
            raise ApplicationConflict("cached waveform artifact has invalid peaks")
        return dict(value)

    # -- versions and diagnostics --------------------------------------

    def versions_for_song(self, song_id: str) -> Mapping[str, Any]:
        self.get_song(song_id)
        versions = self.repository.list_versions(song_id)
        edges = self.repository.list_version_edges(song_id)
        return {
            "nodes": [self.repository.version_node(v) for v in versions],
            "edges": edges,
            "active_version_id": self.get_song(song_id).get("active_version_id"),
        }

    def get_version(self, version_id: str) -> Mapping[str, Any]:
        version = self.repository.get_version(version_id)
        if version is None:
            raise NotFound("version was not found")
        return version

    def compare_versions(self, left_version_id: str, right_version_id: str) -> Mapping[str, Any]:
        """Compare immutable, observed facts without inferring quality."""
        left = self.get_version(left_version_id)
        right = self.get_version(right_version_id)
        if left.get("song_id") != right.get("song_id"):
            raise NotFound("versions do not belong to the same song")
        left_assets = {link["role"]: link["asset"] for link in left.get("asset_links", [])}
        right_assets = {link["role"]: link["asset"] for link in right.get("asset_links", [])}
        roles = sorted(set(left_assets) | set(right_assets))
        asset_diffs: list[dict[str, Any]] = []
        for role in roles:
            left_asset = left_assets.get(role)
            right_asset = right_assets.get(role)
            asset_diffs.append(
                {
                    "role": role,
                    "left_asset_id": left_asset.get("id") if left_asset else None,
                    "right_asset_id": right_asset.get("id") if right_asset else None,
                    "left_content_hash": left_asset.get("content_hash") if left_asset else None,
                    "right_content_hash": right_asset.get("content_hash") if right_asset else None,
                    "same_content": bool(
                        left_asset
                        and right_asset
                        and left_asset.get("content_hash") == right_asset.get("content_hash")
                    ),
                    "size_bytes_delta": (
                        (right_asset.get("size_bytes", 0) - left_asset.get("size_bytes", 0))
                        if left_asset and right_asset
                        else None
                    ),
                    "sample_rate_hz": {
                        "left": left_asset.get("sample_rate_hz") if left_asset else None,
                        "right": right_asset.get("sample_rate_hz") if right_asset else None,
                    },
                }
            )
        return {
            "left_version_id": left_version_id,
            "right_version_id": right_version_id,
            "same_version_content": left_version_id == right_version_id,
            "asset_diffs": asset_diffs,
            "limitations": [
                "Comparison reports stored media facts only; it does not rate Burmese quality.",
                "No provider, performer, consent, rights, or benchmark evidence was inferred.",
            ],
        }

    def select_version(
        self, song_id: str, version_id: str, expected_revision: int
    ) -> Mapping[str, Any]:
        version = self.get_version(version_id)
        if version["song_id"] != song_id:
            raise NotFound("version was not found")
        return self.repository.select_version(
            song_id, version_id, expected_revision=expected_revision
        )

    def finalize_version(self, version_id: str, expected_state: str) -> Mapping[str, Any]:
        version = self.get_version(version_id)
        if version["state"] != expected_state:
            raise ApplicationConflict("version state changed", code="state_conflict")
        if expected_state != "draft":
            raise ApplicationConflict("only draft versions may be finalized", code="state_conflict")
        return self.repository.finalize_version(version_id)

    def diagnose(self, version_id: str, policy_id: str) -> Mapping[str, Any]:
        version = self.get_version(version_id)
        if not policy_id.strip():
            raise ValueError("policy_id must be non-empty")
        claims: list[dict[str, Any]] = []
        limitations = [
            "No subjective Burmese quality rating was inferred.",
            "No provider, performer, consent, or rights evidence was consulted.",
        ]
        for link in version.get("asset_links", []):
            asset = link.get("asset", {})
            status = "observed" if asset.get("sample_rate_hz") else "unknown"
            claims.append(
                {
                    "metric": "media.metadata",
                    "status": status,
                    "asset_id": asset.get("id"),
                    "sample_rate_hz": asset.get("sample_rate_hz"),
                    "frame_count": asset.get("frame_count"),
                }
            )
        return {
            "version_id": version_id,
            "policy_id": policy_id,
            "claims": claims,
            "evidence_refs": [
                link.get("asset", {}).get("id") for link in version.get("asset_links", [])
            ],
            "limitations": limitations,
        }

    # -- jobs and factual analysis -------------------------------------

    def request_analysis(
        self,
        *,
        song_id: str,
        input_version_id: str,
        analyzer_kind: str,
        parameters: Mapping[str, Any],
        operator_id: str,
        idempotency_key: str,
        correlation_id: str,
    ) -> Mapping[str, Any]:
        if analyzer_kind not in {"media.metadata", "audio.metadata"}:
            raise CapabilityUnavailable("only the local media.metadata analyzer is enabled")
        version = self.get_version(input_version_id)
        if version["song_id"] != song_id:
            raise NotFound("version was not found")
        canonical_parameters = _jsonable(parameters)
        return self.repository.create_job(
            kind="analysis.version",
            queue="analysis",
            payload={
                "song_id": song_id,
                "input_version_id": input_version_id,
                "analyzer_kind": analyzer_kind,
                "parameters": canonical_parameters,
            },
            requested_by=operator_id,
            idempotency_key=idempotency_key,
            correlation_id=correlation_id,
            max_attempts=3,
        )

    def run_analysis(self, job_id: str) -> Mapping[str, Any]:
        """Run one analysis job through the carved analysis handler."""
        from .analysis import run_analysis

        return run_analysis(self, job_id)

    def complete_analysis(
        self,
        job_id: str,
        *,
        expected_state: str = "running",
        operation_id: str | None = None,
        input_roles: Mapping[str, str] | None = None,
        output_assets: Sequence[Mapping[str, Any]] = (),
        artifacts: Sequence[Mapping[str, Any]] = (),
    ) -> Mapping[str, Any]:
        """Persist an analyzer result through the carved analysis handler."""
        from .analysis import complete_analysis

        return complete_analysis(
            self,
            job_id,
            expected_state=expected_state,
            operation_id=operation_id,
            input_roles=input_roles,
            output_assets=output_assets,
            artifacts=artifacts,
        )

    def list_jobs(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        state: str | None = None,
        kind: str | None = None,
    ) -> PageResult:
        items, next_cursor = self.repository.list_jobs(
            limit=limit, cursor=cursor, state=state, kind=kind
        )
        return PageResult(tuple(items), next_cursor)

    def get_job(self, job_id: str) -> Mapping[str, Any]:
        job = self.repository.get_job(job_id)
        if job is None:
            raise NotFound("job was not found")
        return job

    def heartbeat_job(self, job_id: str, *, progress: int | None = None) -> Mapping[str, Any]:
        """Refresh a running worker lease through the carved job handler."""
        from .jobs import heartbeat_job

        return heartbeat_job(self, job_id, progress=progress)

    def cancel_job(self, job_id: str, reason: str) -> Mapping[str, Any]:
        """Request durable cancellation through the carved job handler."""
        from .jobs import cancel_job

        return cancel_job(self, job_id, reason)

    def retry_job(
        self, job_id: str, reason: str, *, operator_id: str, correlation_id: str
    ) -> Mapping[str, Any]:
        """Re-queue a failed job through the carved job handler."""
        from .jobs import retry_job

        return retry_job(
            self, job_id, reason, operator_id=operator_id, correlation_id=correlation_id
        )

    # -- query-only surfaces -------------------------------------------

    def page_operators(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        role: str | None = None,
        disabled: bool | None = None,
    ) -> PageResult:
        items, next_cursor = self.repository.list_operators(
            limit=limit, cursor=cursor, role=role, disabled=disabled
        )
        return PageResult(tuple(items), next_cursor)

    def operator(self, operator_id: str) -> Mapping[str, Any]:
        item = self.repository.get_operator(operator_id)
        if item is None:
            raise NotFound("operator was not found")
        return item

    def page_operations(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        operation_type: str | None = None,
    ) -> PageResult:
        items, next_cursor = self.repository.list_operations(
            limit=limit, cursor=cursor, song_id=song_id, operation_type=operation_type
        )
        return PageResult(tuple(items), next_cursor)

    def operation(self, operation_id: str) -> Mapping[str, Any]:
        item = self.repository.get_operation(operation_id)
        if item is None:
            raise NotFound("operation was not found")
        return item

    def page_activities(self, *, limit: int, cursor: str | None = None, song_id: str) -> PageResult:
        items, next_cursor = self.repository.list_activities(
            limit=limit, cursor=cursor, song_id=song_id
        )
        return PageResult(tuple(items), next_cursor)

    def activity(self, activity_id: str) -> Mapping[str, Any]:
        item = self.repository.get_activity(activity_id)
        if item is None:
            raise NotFound("activity was not found")
        return item

    def page_eval_runs(
        self, *, limit: int, cursor: str | None = None, state: str | None = None
    ) -> PageResult:
        items, next_cursor = self.repository.list_eval_runs(limit=limit, cursor=cursor, state=state)
        return PageResult(tuple(items), next_cursor)

    def page_qc_results(
        self, *, version_id: str, limit: int, cursor: str | None = None
    ) -> PageResult:
        self.get_version(version_id)
        items, next_cursor = self.repository.list_qc_results(
            version_id=version_id, limit=limit, cursor=cursor
        )
        return PageResult(tuple(items), next_cursor)

    def qc_result(self, result_id: str) -> Mapping[str, Any]:
        item = self.repository.get_qc_result(result_id)
        if item is None:
            raise NotFound("QC result was not found")
        return item

    def submit_qc(
        self,
        *,
        operator_id: str,
        version_id: str,
        checks: Mapping[str, Any],
        idempotency_key: str | None = None,
    ) -> Mapping[str, Any]:
        if not self.human_gates_enabled:
            raise CapabilityUnavailable("native-speaker QC is not enabled")
        self.get_version(version_id)
        if not isinstance(checks, Mapping) or not checks:
            raise ValueError("checks must be a non-empty object")
        normalized = _jsonable(checks)
        result_id = None
        if idempotency_key:
            digest = hashlib.sha256(
                f"submit-qc:{operator_id}:{idempotency_key}".encode()
            ).hexdigest()[:32]
            result_id = f"qc_{digest}"
            existing = self.repository.get_qc_result(result_id)
            if existing is not None:
                if existing.get("version_id") != version_id or existing.get("checks") != normalized:
                    raise ApplicationConflict(
                        "idempotency key was already used with different QC content",
                        code="idempotency_conflict",
                    )
                return existing
        values: dict[str, Any] = {
            "version_id": version_id,
            "checks": normalized,
            "submitted_by": operator_id,
        }
        if result_id:
            values["id"] = result_id
        try:
            return self.repository.create_qc_result(**values)
        except RuntimeError as exc:
            if str(exc) == "content_conflict":
                raise ApplicationConflict(
                    "QC result conflicts with existing content", code="content_conflict"
                ) from exc
            raise

    def page_performer_tasks(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        song_id: str | None = None,
        state: str | None = None,
        performer_id: str | None = None,
    ) -> PageResult:
        if song_id:
            self.get_song(song_id)
        items, next_cursor = self.repository.list_performer_tasks(
            limit=limit,
            cursor=cursor,
            song_id=song_id,
            state=state,
            performer_id=performer_id,
        )
        return PageResult(tuple(items), next_cursor)

    def performer_task(self, task_id: str) -> Mapping[str, Any]:
        item = self.repository.get_performer_task(task_id)
        if item is None:
            raise NotFound("performer task was not found")
        return item

    def create_performer_task(
        self,
        *,
        operator_id: str,
        song_id: str,
        performer_ref: str,
        rights_evidence_ref: str,
        due_at: datetime | None = None,
        idempotency_key: str | None = None,
    ) -> Mapping[str, Any]:
        if not self.human_gates_enabled:
            raise CapabilityUnavailable("performer rights gate is not enabled")
        self.get_song(song_id)
        for value, name in (
            (performer_ref, "performer_ref"),
            (rights_evidence_ref, "rights_evidence_ref"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        task_id = None
        if idempotency_key:
            digest = hashlib.sha256(
                f"performer-task:{operator_id}:{idempotency_key}".encode()
            ).hexdigest()[:32]
            task_id = f"performer-task_{digest}"
            existing = self.repository.get_performer_task(task_id)
            if existing is not None:
                if any(
                    existing.get(name) != value
                    for name, value in (
                        ("song_id", song_id),
                        ("performer_ref", performer_ref),
                        ("rights_evidence_ref", rights_evidence_ref),
                    )
                ):
                    raise ApplicationConflict(
                        "idempotency key was already used with different task content",
                        code="idempotency_conflict",
                    )
                return existing
        values: dict[str, Any] = {
            "song_id": song_id,
            "performer_ref": performer_ref.strip(),
            "rights_evidence_ref": rights_evidence_ref.strip(),
            "due_at": due_at,
        }
        if task_id:
            values["id"] = task_id
        try:
            return self.repository.create_performer_task(**values)
        except RuntimeError as exc:
            if str(exc) == "content_conflict":
                raise ApplicationConflict(
                    "performer task conflicts with existing content", code="content_conflict"
                ) from exc
            raise

    def page_performance_orders(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        version_id: str | None = None,
        state: str | None = None,
    ) -> PageResult:
        if version_id:
            self.get_version(version_id)
        items, next_cursor = self.repository.list_performance_orders(
            limit=limit, cursor=cursor, version_id=version_id, state=state
        )
        return PageResult(tuple(items), next_cursor)

    def performance_order(self, order_id: str) -> Mapping[str, Any]:
        item = self.repository.get_performance_order(order_id)
        if item is None:
            raise NotFound("performance order was not found")
        return item

    def create_performance_order(
        self,
        *,
        operator_id: str,
        version_id: str,
        assignments: Sequence[Mapping[str, Any]] = (),
        performer_task_id: str | None = None,
        clone_licence_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> Mapping[str, Any]:
        """Create a human-recording order without making source decisions.

        The first intranet slice intentionally accepts only explicit human
        assignments. Clone/TTS execution remains a separate, evidence-bound
        capability and is rejected rather than silently promoted here.
        """
        self.get_version(version_id)
        if not isinstance(assignments, Sequence) or isinstance(assignments, (str, bytes)):
            raise ValueError("assignments must be a sequence of objects")
        normalized: list[dict[str, Any]] = []
        for index, assignment in enumerate(assignments):
            if not isinstance(assignment, Mapping):
                raise ValueError(f"assignment {index} must be an object")
            source = assignment.get("source")
            role = assignment.get("role")
            if source != "human":
                raise CapabilityUnavailable(
                    "only explicit human performance assignments are enabled"
                )
            if not isinstance(role, str) or not role.strip():
                raise ValueError(f"assignment {index} role must be non-empty")
            normalized.append(_jsonable(dict(assignment)))
        normalized_key = _jsonable(normalized)
        order_id = None
        if idempotency_key:
            digest = hashlib.sha256(
                f"performance-order:{operator_id}:{idempotency_key}".encode()
            ).hexdigest()[:32]
            order_id = f"performance-order_{digest}"
            existing = self.repository.get_performance_order(order_id)
            if existing is not None:
                if (
                    existing.get("version_id") != version_id
                    or existing.get("assignments") != normalized_key
                ):
                    raise ApplicationConflict(
                        "idempotency key was already used with different order content",
                        code="idempotency_conflict",
                    )
                return existing
        values: dict[str, Any] = {
            "version_id": version_id,
            "performer_task_id": performer_task_id,
            "assignments": normalized_key,
            "clone_licence_id": clone_licence_id,
            "created_by": operator_id,
        }
        if order_id:
            values["id"] = order_id
        try:
            return self.repository.create_performance_order(**values)
        except RuntimeError as exc:
            if str(exc) == "content_conflict":
                raise ApplicationConflict(
                    "performance order conflicts with existing content", code="content_conflict"
                ) from exc
            raise

    def transition_performance_order(
        self, order_id: str, next_state: str, *, expected_revision: int
    ) -> Mapping[str, Any]:
        if not isinstance(next_state, str) or not next_state.strip():
            raise ValueError("next_state must be non-empty")
        try:
            return self.repository.transition_performance_order(
                order_id, next_state, expected_revision=expected_revision
            )
        except KeyError as exc:
            raise NotFound("performance order was not found") from exc
        except RuntimeError as exc:
            code = str(exc)
            if code in {"revision_conflict", "invalid_transition"}:
                raise ApplicationConflict(
                    "performance order state cannot be changed", code=code
                ) from exc
            raise

    def create_eval_run(
        self,
        *,
        spec_id: str,
        spec_hash: str,
        candidate: str,
        dataset_hash: str,
        operator_id: str,
        idempotency_key: str | None = None,
        objectives: Sequence[Mapping[str, Any]] = (),
    ) -> Mapping[str, Any]:
        if not isinstance(spec_id, str) or not spec_id.strip():
            raise ValueError("spec_id must be non-empty")
        if not isinstance(candidate, str) or not candidate.strip():
            raise ValueError("candidate must be non-empty")
        for value, name in ((spec_hash, "spec_hash"), (dataset_hash, "dataset_hash")):
            if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
                raise ValueError(f"{name} must be a lowercase sha256")
        normalized_objectives: list[dict[str, Any]] = []
        for objective in objectives:
            if not isinstance(objective, Mapping):
                raise ValueError("evaluation objectives must be objects")
            metric_id = objective.get("metric_id")
            if not isinstance(metric_id, str) or not metric_id.strip():
                raise ValueError("evaluation objective metric_id must be non-empty")
            coverage = objective.get("required_coverage", 1)
            raters = objective.get("required_raters", 1)
            if (
                isinstance(coverage, bool)
                or not isinstance(coverage, int)
                or coverage <= 0
                or isinstance(raters, bool)
                or not isinstance(raters, int)
                or raters <= 0
            ):
                raise ValueError(
                    "evaluation objective coverage and raters must be positive integers"
                )
            threshold = objective.get("threshold", objective.get("threshold_json", {}))
            if not isinstance(threshold, Mapping):
                raise ValueError("evaluation objective threshold must be an object")
            normalized_objectives.append(
                {
                    "metric_id": metric_id.strip(),
                    "required_coverage": coverage,
                    "required_raters": raters,
                    "threshold": _jsonable(threshold),
                }
            )
        if len({item["metric_id"] for item in normalized_objectives}) != len(normalized_objectives):
            raise ApplicationConflict(
                "evaluation objectives contain duplicate metrics", code="spec_binding_mismatch"
            )
        run_id = None
        if idempotency_key:
            digest = hashlib.sha256(
                f"create-eval:{operator_id}:{idempotency_key}".encode()
            ).hexdigest()[:32]
            run_id = f"eval_{digest}"
            existing = self.repository.get_eval_run(run_id)
            if existing is not None:
                identity = (
                    existing.get("spec_id"),
                    existing.get("spec_hash"),
                    existing.get("candidate"),
                    existing.get("dataset_hash"),
                )
                if identity != (spec_id, spec_hash, candidate, dataset_hash):
                    raise ApplicationConflict(
                        "idempotency key was already used with different evaluation content",
                        code="idempotency_conflict",
                    )
                return existing
        values = {"run_id": run_id} if run_id else {}
        return self.repository.create_eval_run(
            spec_id=spec_id,
            spec_hash=spec_hash,
            candidate=candidate,
            dataset_hash=dataset_hash,
            operator_id=operator_id,
            objectives=tuple(normalized_objectives),
            **values,
        )

    def eval_run(self, run_id: str) -> Mapping[str, Any]:
        run = self.repository.get_eval_run(run_id)
        if run is None:
            raise NotFound("eval run was not found")
        value = dict(run)
        getter = getattr(self.repository, "list_eval_objectives", None)
        value["objectives"] = (
            [dict(item) for item in cast(Any, getter)(run_id)] if callable(getter) else []
        )
        return value

    def close_eval_run(self, run_id: str, expected_state: str) -> Mapping[str, Any]:
        run = self.eval_run(run_id)
        if run["state"] != expected_state:
            raise ApplicationConflict("eval run state changed", code="state_conflict")
        if not self.human_gates_enabled:
            raise CapabilityUnavailable("real evaluation evidence gate is not enabled")
        objectives_getter = getattr(self.repository, "list_eval_objectives", None)
        ratings_getter = getattr(self.repository, "list_ratings", None)
        objectives = (
            list(cast(Any, objectives_getter)(run_id)) if callable(objectives_getter) else []
        )
        ratings = list(cast(Any, ratings_getter)(run_id)) if callable(ratings_getter) else []
        metric_results: list[dict[str, Any]] = []
        for objective in objectives:
            metric_id = str(objective.get("metric_id", ""))
            metric_ratings = [item for item in ratings if item.get("metric_id") == metric_id]
            values = [item.get("value") for item in metric_ratings]
            if any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isinstance(value, (int, float))
                for value in values
            ):
                raise ApplicationConflict(
                    f"metric {metric_id} contains a non-numeric rating",
                    code="invalid_rating_domain",
                )
            required_coverage = int(objective.get("required_coverage", 1))
            required_raters = int(objective.get("required_raters", 1))
            coverage = len({str(item.get("item_id")) for item in metric_ratings})
            raters = len({str(item.get("rater_id")) for item in metric_ratings})
            if coverage < required_coverage:
                raise ApplicationConflict(
                    f"metric {metric_id} coverage is incomplete", code="coverage_incomplete"
                )
            if raters < required_raters:
                raise ApplicationConflict(
                    f"metric {metric_id} rater coverage is incomplete",
                    code="raters_incomplete",
                )
            threshold = objective.get("threshold", {})
            metric_passed = True
            if isinstance(threshold, Mapping):
                if "minimum" in threshold:
                    metric_passed = (
                        metric_passed and bool(values) and min(values) >= threshold["minimum"]
                    )
                if "maximum" in threshold:
                    metric_passed = (
                        metric_passed and bool(values) and max(values) <= threshold["maximum"]
                    )
            metric_results.append(
                {
                    "metric_id": metric_id,
                    "coverage": coverage,
                    "raters": raters,
                    "values": values,
                    "passed": metric_passed,
                }
            )
        result = {
            "metrics": metric_results,
            "passed": bool(metric_results) and all(item["passed"] for item in metric_results),
        }
        close = self.repository.close_eval_run
        try:
            return close(run_id, result=result, passed=result["passed"])
        except TypeError:
            return close(run_id)

    def submit_rating(
        self, run_id: str, item_id: str, metric_id: str, value: Any, operator_id: str
    ) -> Mapping[str, Any]:
        run = self.eval_run(run_id)
        if run.get("state") != "open":
            raise ApplicationConflict("evaluation run is closed", code="run_closed")
        if not self.human_gates_enabled:
            raise CapabilityUnavailable("native-speaker ratings are not enabled")
        objectives_getter = getattr(self.repository, "list_eval_objectives", None)
        if callable(objectives_getter):
            objectives = list(cast(Any, objectives_getter)(run_id))
            if objectives and metric_id not in {item.get("metric_id") for item in objectives}:
                raise ApplicationConflict(
                    "metric is not declared by the evaluation spec", code="metric_not_declared"
                )
        try:
            return self.repository.create_rating(
                run_id=run_id,
                item_id=item_id,
                metric_id=metric_id,
                value=_jsonable(value),
                operator_id=operator_id,
            )
        except RuntimeError as exc:
            if str(exc) in {"content_conflict", "duplicate_rating"}:
                raise ApplicationConflict("rating already exists", code="duplicate_rating") from exc
            raise

    def page_evidence(
        self,
        *,
        limit: int,
        cursor: str | None = None,
        spec_id: str | None = None,
        candidate: str | None = None,
    ) -> PageResult:
        items, next_cursor = self.repository.list_evidence(
            limit=limit, cursor=cursor, spec_id=spec_id, candidate=candidate
        )
        return PageResult(tuple(items), next_cursor)

    def evidence(
        self,
        run_id: str,
        *,
        spec_id: str | None = None,
        spec_hash: str | None = None,
        candidate: str | None = None,
    ) -> Mapping[str, Any]:
        item = self.repository.get_evidence(
            run_id, spec_id=spec_id, spec_hash=spec_hash, candidate=candidate
        )
        if item is None:
            raise NotFound("evidence was not found")
        return item

    def page_benchmarks(self, *, limit: int, cursor: str | None = None) -> PageResult:
        items, next_cursor = self.repository.list_benchmarks(limit=limit, cursor=cursor)
        return PageResult(tuple(items), next_cursor)

    def benchmark(self, profile_id: str) -> Mapping[str, Any]:
        item = self.repository.get_benchmark(profile_id)
        if item is None:
            return {
                "profile_id": profile_id,
                "status": "unknown",
                "evidence_ref": None,
                "observed_at": None,
            }
        return item

    def providers(self) -> Sequence[Mapping[str, Any]]:
        return self.repository.list_providers()

    def storage_status(self) -> Mapping[str, Any]:
        status = getattr(self.object_store, "status", None)
        if callable(status):
            value = status()
            if isinstance(value, Mapping):
                result = dict(value)
            else:
                result = {}
        else:
            result = dict(self.repository.storage_status())
        result["durable_reference_count"] = len(self._object_references())
        audit_reader = getattr(self.object_store, "deletion_audit", None)
        if callable(audit_reader):
            try:
                typed_audit_reader = cast(Callable[[], Iterable[Any]], audit_reader)
                result["deletion_audit_count"] = len(tuple(typed_audit_reader()))
            except Exception:
                result["deletion_audit_count"] = None
        return result

    def _object_references(self) -> tuple[str, ...]:
        getter = getattr(self.repository, "list_object_references", None)
        if not callable(getter):
            return ()
        typed_getter = cast(Callable[[], Iterable[Any]], getter)
        values = typed_getter()
        return tuple(sorted({str(value) for value in values if isinstance(value, str) and value}))

    def _managed_object_store(self) -> ManagedObjectStore:
        """Return the lifecycle-capable store or fail closed with a clear error."""

        store = self.object_store
        if not all(
            callable(getattr(store, name, None)) for name in ("sweep_expired", "deletion_audit")
        ):
            raise CapabilityUnavailable("object storage lifecycle controls are unavailable")
        return cast(ManagedObjectStore, store)

    def scan_orphans(
        self,
        *,
        now: datetime | None = None,
        grace_seconds: int = 24 * 60 * 60,
        operator_id: str | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Build a read-only, deterministic inventory of unreferenced objects."""

        if grace_seconds <= 0:
            raise ValueError("grace_seconds must be positive")
        inventory = build_orphan_inventory(
            self._managed_object_store(),
            referenced_uris=self._object_references(),
            now=now,
            grace_period=timedelta(seconds=grace_seconds),
        )
        result = inventory.as_dict()
        if operator_id:
            _, audit_row = self._run_db_with_audit(
                lambda: None,
                operator_id=operator_id,
                action="storage.orphan_scan",
                resource_type="orphan_inventory",
                resource_id=str(result["inventory_sha256"]),
                correlation_id=correlation_id,
                details={"candidate_count": len(result.get("candidates", []))},
            )
            result["audit_id"] = audit_row.get("id")
        return result

    def approve_orphan_inventory(
        self,
        inventory: Mapping[str, Any],
        *,
        approved_by: str,
        actor_role: str,
        now: datetime | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Create an admin-only approval bound to the exact inventory hash."""

        parsed = _parse_orphan_inventory(inventory)
        approval = approve_inventory(
            parsed,
            approved_by=approved_by,
            actor_role=actor_role,
            now=now,
        )
        result = approval.as_dict()
        _, audit_row = self._run_db_with_audit(
            lambda: None,
            operator_id=approved_by,
            action="storage.orphan_approve",
            resource_type="orphan_inventory",
            resource_id=str(result["inventory_sha256"]),
            correlation_id=correlation_id,
            details={"approval_id": result["approval_id"]},
        )
        result["audit_id"] = audit_row.get("id")
        return result

    def cleanup_orphan_inventory(
        self,
        inventory: Mapping[str, Any],
        approval: Mapping[str, Any] | None,
        *,
        operator_id: str,
        actor_role: str,
        dry_run: bool = True,
        now: datetime | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Run a dry-run or exact approved orphan cleanup and audit it."""

        parsed_inventory = _parse_orphan_inventory(inventory)
        parsed_approval = _parse_cleanup_approval(approval) if approval is not None else None
        audits = cleanup_orphans(
            self._managed_object_store(),
            parsed_inventory,
            parsed_approval,
            referenced_uris=self._object_references(),
            actor_role=actor_role,
            now=now,
            dry_run=dry_run,
        )
        audit_rows: list[dict[str, Any]] = []
        with self._transaction() as transaction:
            for item in audits:
                row = self.repository.add_audit(
                    operator_id=operator_id,
                    action="storage.orphan_cleanup",
                    resource_type="object",
                    resource_id=item.object_uri,
                    correlation_id=correlation_id,
                    details={
                        "bucket": item.bucket,
                        "key": item.key,
                        "object_hash": item.object_hash,
                        "reason": item.reason,
                        "dry_run": dry_run,
                    },
                )
                audit_rows.append(dict(row) if isinstance(row, Mapping) else {})
            summary = self.repository.add_audit(
                operator_id=operator_id,
                action="storage.orphan_cleanup.dry_run" if dry_run else "storage.orphan_cleanup",
                resource_type="orphan_inventory",
                resource_id=parsed_inventory.inventory_sha256,
                correlation_id=correlation_id,
                details={
                    "approval_id": parsed_approval.approval_id if parsed_approval else None,
                    "candidate_count": len(parsed_inventory.candidates),
                    "deleted_count": len(audits),
                    "dry_run": dry_run,
                },
            )
            if isinstance(summary, Mapping):
                audit_rows.append(dict(summary))
            commit = getattr(transaction, "commit", None)
            if callable(commit):
                commit()
        return {
            "inventory_sha256": parsed_inventory.inventory_sha256,
            "approval_id": parsed_approval.approval_id if parsed_approval else None,
            "dry_run": dry_run,
            "candidate_count": len(parsed_inventory.candidates),
            "deleted_count": len(audits),
            "deletions": [
                {
                    "bucket": item.bucket,
                    "key": item.key,
                    "object_uri": item.object_uri,
                    "object_hash": item.object_hash,
                    "deleted_at": item.deleted_at,
                    "reason": item.reason,
                }
                for item in audits
            ],
            "audit_ids": [row.get("id") for row in audit_rows if row.get("id")],
        }

    def sweep_expired_ingestion(
        self,
        *,
        operator_id: str,
        now: datetime | None = None,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Delete only expired ingestion objects through the adapter policy."""

        sweep = getattr(self._managed_object_store(), "sweep_expired", None)
        if not callable(sweep):
            raise CapabilityUnavailable("ingestion expiry sweep is unavailable")
        typed_sweep = cast(Callable[[object | None], Iterable[Any]], sweep)
        audits = tuple(typed_sweep(now))
        audit_ids: list[str] = []
        with self._transaction() as transaction:
            for item in audits:
                row = self.repository.add_audit(
                    operator_id=operator_id,
                    action="storage.ingestion_expire",
                    resource_type="object",
                    resource_id=item.object_uri,
                    correlation_id=correlation_id,
                    details={
                        "bucket": item.bucket,
                        "key": item.key,
                        "object_hash": item.object_hash,
                        "reason": item.reason,
                    },
                )
                if isinstance(row, Mapping) and row.get("id"):
                    audit_ids.append(str(row["id"]))
            summary = self.repository.add_audit(
                operator_id=operator_id,
                action="storage.ingestion_sweep",
                resource_type="object_collection",
                resource_id="reference-ingestion",
                correlation_id=correlation_id,
                details={"deleted_count": len(audits)},
            )
            if isinstance(summary, Mapping) and summary.get("id"):
                audit_ids.append(str(summary["id"]))
            commit = getattr(transaction, "commit", None)
            if callable(commit):
                commit()
        return {
            "deleted_count": len(audits),
            "audit_ids": audit_ids,
            "deletions": [
                {
                    "bucket": item.bucket,
                    "key": item.key,
                    "object_uri": item.object_uri,
                    "object_hash": item.object_hash,
                    "deleted_at": item.deleted_at,
                    "reason": item.reason,
                }
                for item in audits
            ],
        }

    def verify_asset_integrity(
        self,
        asset_id: str,
        *,
        operator_id: str,
        correlation_id: str | None = None,
    ) -> Mapping[str, Any]:
        """Read and hash one asset, returning only measured integrity facts."""

        asset = self.get_asset(asset_id)
        try:
            digest = hashlib.sha256()
            size = 0
            for chunk in self.iter_asset_bytes(asset_id):
                if not isinstance(chunk, bytes):
                    raise TypeError("asset stream returned non-bytes")
                digest.update(chunk)
                size += len(chunk)
            observed_hash = digest.hexdigest()
        except ApplicationConflict:
            raise
        except Exception as exc:
            raise CapabilityUnavailable("asset bytes are unavailable for verification") from exc
        expected_hash = str(asset.get("content_hash", ""))
        expected_size = int(asset.get("size_bytes", size))
        if observed_hash != expected_hash or size != expected_size:
            raise ApplicationConflict("asset failed its integrity check", code="content_conflict")
        with self._transaction() as transaction:
            audit_row = self.repository.add_audit(
                operator_id=operator_id,
                action="storage.asset_verify",
                resource_type="asset",
                resource_id=asset_id,
                correlation_id=correlation_id,
                details={"content_hash": observed_hash, "size_bytes": size, "status": "passed"},
            )
            commit = getattr(transaction, "commit", None)
            if callable(commit):
                commit()
        return {
            "asset_id": asset_id,
            "status": "passed",
            "content_hash": observed_hash,
            "size_bytes": size,
            "audit_id": audit_row.get("id") if isinstance(audit_row, Mapping) else None,
        }

    def object_storage_health(self) -> str:
        """Return a bounded health state without inventing provider readiness."""
        check = getattr(self.object_store, "health_check", None)
        if callable(check):
            value = str(check())
            return value if value in {"ready", "unavailable", "unknown"} else "unknown"
        return "unknown"
