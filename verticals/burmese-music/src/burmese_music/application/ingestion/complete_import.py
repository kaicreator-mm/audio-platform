"""Complete-provider-multipart / import-completed-upload ingestion handler."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from adapters.storage import CapabilityUnavailable as ObjectCapabilityUnavailable

from ..errors import ApplicationConflict, CapabilityUnavailable, NotFound
from ._common import cas_transition, confined_upload_path, restore_multipart_upload_state


def _imported_replay(service: Any, session: Mapping[str, Any]) -> Mapping[str, Any]:
    asset_id = session.get("asset_id")
    asset = service.repository.get_asset(str(asset_id)) if asset_id else None
    version = (
        service.repository.get_version_for_asset(session["song_id"], str(asset_id))
        if asset_id
        else None
    )
    if asset is None or version is None:
        raise ApplicationConflict(
            "imported upload references missing durable records",
            code="content_conflict",
        )
    return {
        "asset": asset,
        "version": version,
        "song": service.get_song(session["song_id"]),
    }


def import_upload(
    service: Any,
    *,
    upload_id: str,
    completed_parts: Sequence[Mapping[str, Any]],
    operator_id: str,
    correlation_id: str | None = None,
) -> Mapping[str, Any]:
    session = service.repository.get_upload_session(upload_id)
    if session is None:
        raise NotFound("upload session was not found")
    if session["operator_id"] != operator_id:
        raise ApplicationConflict("upload belongs to another operator", code="forbidden")
    if session.get("state") == "imported":
        return _imported_replay(service, session)
    _ensure_upload_active_for_import(service, session)
    completed_for_import: tuple[Mapping[str, Any], ...] | None = None
    if session.get("multipart") and session["state"] != "completed":
        completed_for_import = _complete_multipart_upload(service, session, completed_parts)
        # The provider completion is durable outside our process, but the
        # upload row remains part of the import transaction below.
        session = dict(session)
        session["state"] = "completed"
        session["completed_parts"] = list(completed_for_import)
    if session["state"] not in {"completed", "complete"}:
        raise ApplicationConflict("upload is not complete", code="state_conflict")
    path = confined_upload_path(service, session)
    object_key = str(session.get("object_key") or f"uploads/{upload_id}/{session['content_hash']}")
    object_uri = session.get("object_uri")
    if not isinstance(object_uri, str):
        object_uri = service.object_store.uri("reference-ingestion", object_key)
    observed_hash, observed_size = _materialize_upload(service, session, path, object_uri)
    if observed_hash != session["content_hash"]:
        raise ApplicationConflict(
            "completed upload failed its integrity check", code="content_conflict"
        )
    object_key = str(session.get("object_key") or f"uploads/{upload_id}/{observed_hash}")
    object_uri = service.object_store.uri("reference-ingestion", object_key)
    if not service.object_store.exists("reference-ingestion", object_key):
        put_file = getattr(service.object_store, "put_file", None)
        if callable(put_file):
            object_uri = put_file(
                "reference-ingestion", object_key, path, media_type=session["media_type"]
            )
        else:
            object_uri = service.object_store.put(
                "reference-ingestion",
                object_key,
                path.read_bytes(),
                media_type=session["media_type"],
            )
    asset_id = "asset_" + observed_hash[:32]
    asset = service.repository.get_asset(asset_id)
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        raise ApplicationConflict("completed upload bytes are missing", code="content_conflict")
    metadata = _probe_media(path)

    def persist_import() -> Mapping[str, Any]:
        nonlocal asset
        if asset is None:
            asset = service.repository.create_asset(
                asset_id=asset_id,
                kind="audio.source",
                object_uri=object_uri,
                content_hash=observed_hash,
                size_bytes=observed_size,
                media_type=session["media_type"],
                sample_rate_hz=metadata.get("sample_rate_hz"),
                frame_count=metadata.get("frame_count"),
                source_path=str(path),
                metadata=metadata,
                operator_id=operator_id,
            )
        version = service.repository.get_version_for_asset(session["song_id"], asset_id)
        if version is None:
            version = service.repository.create_version(
                song_id=session["song_id"],
                asset_id=asset_id,
                role="audio.source",
                operator_id=operator_id,
            )
        song = service.get_song(session["song_id"])
        if song.get("active_version_id") is None:
            song = service.repository.select_version(
                song["id"], version["id"], expected_revision=song["revision"]
            )
        if completed_for_import is not None:
            cas_transition(
                lambda: service.repository.mark_upload_complete(upload_id, completed_for_import)
            )
        cas_transition(lambda: service.repository.mark_upload_imported(upload_id, asset_id))
        return {"asset": asset, "version": version, "song": song}

    with service._transaction() as transaction:
        result = persist_import()
        service.repository.add_audit(
            operator_id=operator_id,
            action="asset.import",
            resource_type="asset",
            resource_id=asset_id,
            correlation_id=correlation_id,
            details={
                "upload_id": upload_id,
                "content_hash": observed_hash,
                "size_bytes": observed_size,
                "multipart": bool(session.get("multipart")),
            },
        )
        commit = getattr(transaction, "commit", None)
        if callable(commit):
            commit()
    return result


def _ensure_upload_active_for_import(service: Any, session: Mapping[str, Any]) -> None:
    from ._common import ensure_upload_active

    ensure_upload_active(service, session, allow_completed=True)


def _complete_multipart_upload(
    service: Any,
    session: Mapping[str, Any],
    completed_parts: Sequence[Mapping[str, Any]],
) -> tuple[Mapping[str, Any], ...]:
    """Complete the provider multipart upload and return the selected parts.

    This is deliberately only the provider operation.  The durable platform
    transition (``upload_sessions.id`` -> ``completed`` -> ``imported``) is a
    separate operation owned by :func:`import_upload` so the provider multipart
    upload ID can never be passed to platform persistence.
    """

    from adapters.storage import MultipartPart

    provider_multipart_upload_id = session.get("multipart_upload_id")
    if not isinstance(provider_multipart_upload_id, str) or not provider_multipart_upload_id:
        raise CapabilityUnavailable("multipart upload provider session is unavailable")
    restore_multipart_upload_state(service, session, provider_multipart_upload_id)
    parts: list[Any] = []
    for item in completed_parts or session.get("completed_parts", []):
        if not isinstance(item, Mapping):
            raise ApplicationConflict("completed_parts contains an invalid entry")
        try:
            parts.append(
                MultipartPart(
                    part_number=int(item["part_number"]),
                    etag=str(item["etag"]),
                    size_bytes=int(item["size_bytes"]),
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ApplicationConflict("completed_parts contains an invalid entry") from exc
    try:
        metadata = service.object_store.complete_multipart(provider_multipart_upload_id, parts)
    except ObjectCapabilityUnavailable as exc:
        raise CapabilityUnavailable("multipart completion is unavailable") from exc
    if metadata.content_hash != session.get("content_hash") or metadata.size_bytes != session.get(
        "size_bytes"
    ):
        raise ApplicationConflict("completed multipart object failed its integrity check")
    return tuple(dict(item) for item in (completed_parts or session.get("completed_parts", [])))


def _materialize_upload(
    service: Any,
    session: Mapping[str, Any],
    path: Any,
    object_uri: str,
) -> tuple[str, int]:
    """Materialize an upload into the confined path while hashing in chunks."""

    import hashlib
    from collections.abc import Iterable
    from typing import cast
    from urllib.parse import urlsplit

    expected_size = int(session["size_bytes"])
    path.parent.mkdir(parents=True, exist_ok=True)
    parsed = urlsplit(object_uri)
    iterator = getattr(service.object_store, "iter_bytes", None)
    provider_error: Exception | None = None
    if (
        callable(iterator)
        and parsed.scheme in {"filesystem", "s3"}
        and parsed.netloc
        and parsed.path
    ):
        temporary = path.with_name(f".{path.name}.download")
        try:
            digest = hashlib.sha256()
            size = 0
            with temporary.open("wb") as handle:
                stream = cast(Iterable[bytes], iterator(parsed.netloc, parsed.path.lstrip("/")))
                for chunk in stream:
                    if not isinstance(chunk, bytes):
                        raise TypeError("object iterator returned non-bytes")
                    size += len(chunk)
                    if size > expected_size:
                        raise ApplicationConflict(
                            "completed upload exceeds its declared size",
                            code="content_conflict",
                        )
                    digest.update(chunk)
                    handle.write(chunk)
            if size != expected_size:
                raise ApplicationConflict(
                    "completed upload size does not match its session",
                    code="content_conflict",
                )
            temporary.replace(path)
            return digest.hexdigest(), size
        except Exception as exc:
            provider_error = exc
            temporary.unlink(missing_ok=True)
    if path.is_file():
        observed_hash = _hash_file(path)
        return observed_hash, path.stat().st_size
    raise ApplicationConflict(
        "completed upload bytes are missing", code="content_conflict"
    ) from provider_error


def _hash_file(path: Any) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _probe_media(path: Any) -> dict[str, Any]:
    # Imported lazily to avoid an import cycle with library.py.
    from burmese_music.application.library import probe_media

    return probe_media(path)


__all__ = ["import_upload"]
