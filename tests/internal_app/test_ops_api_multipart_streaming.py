"""P0-06: multipart part uploads are streamed with a hard bounded part size.

The fallback multipart endpoint used to accept ``body: bytes``, so FastAPI
materialized an arbitrarily large request before the adapter could reject it.
These tests drive the streamed path and prove an oversized part is rejected
without all its bytes being consumed, and that stream failures never persist a
durable part record.
"""

from __future__ import annotations

import asyncio
import hashlib
from typing import Any

import pytest
from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings
from burmese_music.application import ApplicationConflict
from fastapi.testclient import TestClient
from pydantic import SecretStr

PART_SIZE = 16 * 1024 * 1024
SESSION_SIZE = 32 * 1024 * 1024
CHUNK = 1024 * 1024
TOKEN = "t" * 32


class _CountingChunks:
    """Async chunk source that reports how many bytes were consumed."""

    def __init__(self, *, total: int, chunk: int = CHUNK) -> None:
        self._total = total
        self._chunk = chunk
        self.emitted = 0

    def __aiter__(self) -> _CountingChunks:
        return self

    async def __anext__(self) -> bytes:
        if self.emitted >= self._total:
            raise StopAsyncIteration
        size = min(self._chunk, self._total - self.emitted)
        self.emitted += size
        return b"x" * size


class _FailingChunks:
    """Async chunk source that fails mid-stream."""

    def __init__(self, *, fail_after: int) -> None:
        self._remaining = fail_after
        self.emitted = 0

    def __aiter__(self) -> _FailingChunks:
        return self

    async def __anext__(self) -> bytes:
        if self.emitted >= self._remaining:
            raise ConnectionError("client disconnected")
        size = min(CHUNK, self._remaining - self.emitted)
        self.emitted += size
        return b"y" * size


def _container(tmp_path: Any) -> Any:
    settings = Settings(
        database_url="sqlite://",
        dev_token=SecretStr(TOKEN),
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
        human_gates_enabled=True,
    )
    return build_test_container(settings)


def _multipart_service(tmp_path: Any) -> tuple[Any, Any]:
    container = _container(tmp_path)
    service = container.service
    song = service.create_song("Streamed multipart", "operator_local")
    session = service.create_upload_session(
        song_id=song["id"],
        filename="streamed.wav",
        media_type="audio/wav",
        size_bytes=SESSION_SIZE,
        content_hash=hashlib.sha256(b"x" * SESSION_SIZE).hexdigest(),
        multipart=True,
        operator_id="operator_local",
        correlation_id="p06-session",
    )
    upload_id = session["upload_id"]
    token = session["requests"][0]["headers"]["X-Upload-Token"]
    return service, (upload_id, token)


def test_oversize_part_stream_is_rejected_without_consuming_the_whole_body(tmp_path) -> None:
    service, (upload_id, token) = _multipart_service(tmp_path)
    chunks = _CountingChunks(total=20 * 1024 * 1024)  # 20 MiB, 4 MiB over the limit

    with pytest.raises(ApplicationConflict) as excinfo:
        asyncio.run(service.write_upload_part_stream(upload_id, 1, chunks, token))
    assert excinfo.value.code == "content_conflict"

    # The stream was aborted as soon as the limit was crossed; the full 20 MiB
    # body was never consumed and never materialized.
    assert chunks.emitted <= PART_SIZE + CHUNK, chunks.emitted
    assert chunks.emitted < 20 * 1024 * 1024
    session = service.repository.get_upload_session(upload_id)
    assert session["completed_parts"] == []
    assert session["state"] in {"created", "uploading"}


def test_stream_failure_does_not_persist_a_durable_part(tmp_path) -> None:
    service, (upload_id, token) = _multipart_service(tmp_path)
    chunks = _FailingChunks(fail_after=2 * CHUNK)

    with pytest.raises(ApplicationConflict) as excinfo:
        asyncio.run(service.write_upload_part_stream(upload_id, 1, chunks, token))
    assert excinfo.value.code == "content_conflict"

    session = service.repository.get_upload_session(upload_id)
    assert session["completed_parts"] == []


def test_ordinary_part_streaming_behavior_is_unchanged(tmp_path) -> None:
    service, (upload_id, token) = _multipart_service(tmp_path)
    chunks = _CountingChunks(total=CHUNK)  # exactly one 1 MiB chunk, well within limits

    result = asyncio.run(
        service.write_upload_part_stream(upload_id, 1, chunks, token, operator_id="operator_local")
    )
    assert result["state"] == "uploading"
    assert result["part_number"] == 1
    assert result["size_bytes"] == CHUNK
    assert chunks.emitted == CHUNK
    session = service.repository.get_upload_session(upload_id)
    assert [part["part_number"] for part in session["completed_parts"]] == [1]


def test_http_oversize_part_returns_stable_client_error_shape(tmp_path) -> None:
    container = _container(tmp_path)
    client = TestClient(build_app(container.settings, container))
    service = container.service
    song = service.create_song("HTTP streamed multipart", "operator_local")
    session = service.create_upload_session(
        song_id=song["id"],
        filename="http.wav",
        media_type="audio/wav",
        size_bytes=SESSION_SIZE,
        content_hash=hashlib.sha256(b"x" * SESSION_SIZE).hexdigest(),
        multipart=True,
        operator_id="operator_local",
        correlation_id="p06-http",
    )
    upload_id = session["upload_id"]
    token = session["requests"][0]["headers"]["X-Upload-Token"]
    with client:
        response = client.put(
            f"/api/assets/uploads/{upload_id}/parts/1",
            content=b"z" * (PART_SIZE + CHUNK),
            headers={
                "Authorization": f"Bearer {TOKEN}",
                "Idempotency-Key": "p06-http-part-1",
                "X-Upload-Token": token,
            },
        )
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "content_conflict"
        assert response.json()["error"]["request_id"]

    session = service.repository.get_upload_session(upload_id)
    assert session["completed_parts"] == []
