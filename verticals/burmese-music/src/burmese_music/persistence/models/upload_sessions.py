from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UploadSession:
    id: str
    operator_id: str
    song_id: str
    bucket: str
    object_key: str
    content_hash: str
    size_bytes: int
    media_type: str
    mode: str
    state: str
    expires_at: str
    multipart_upload_id: str | None = None
    completed_parts: tuple[dict[str, object], ...] = ()
    object_uri: str | None = None
    revision: int = 0
    created_at: str = ""
    updated_at: str = ""

    __tablename__ = "upload_sessions"
