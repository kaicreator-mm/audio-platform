from __future__ import annotations

import pytest
from adapters.storage.buckets import ensure_bucket


class _NotFound(Exception):
    response = {"Error": {"Code": "404"}}


class _Client:
    def __init__(self, *, exists: bool) -> None:
        self.exists = exists
        self.created: list[str] = []

    def head_bucket(self, *, Bucket: str) -> None:
        if not self.exists:
            raise _NotFound()

    def create_bucket(self, *, Bucket: str) -> None:
        self.created.append(Bucket)


def test_ensure_bucket_is_idempotent() -> None:
    existing = _Client(exists=True)
    assert ensure_bucket(existing, "audio-assets") == "existing"
    assert existing.created == []

    missing = _Client(exists=False)
    assert ensure_bucket(missing, "audio-assets") == "created"
    assert missing.created == ["audio-assets"]


def test_ensure_bucket_does_not_hide_authorization_failures() -> None:
    class ForbiddenClient:
        def head_bucket(self, *, Bucket: str) -> None:
            error = RuntimeError("forbidden")
            error.response = {"Error": {"Code": "403"}}
            raise error

    with pytest.raises(RuntimeError, match="forbidden"):
        ensure_bucket(ForbiddenClient(), "audio-assets")
