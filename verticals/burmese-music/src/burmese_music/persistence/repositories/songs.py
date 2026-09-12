from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import update


class SongRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, song_id: str) -> Mapping[str, Any] | None:
        return self.store.get_song(song_id)

    def add(self, song: Mapping[str, Any]) -> Mapping[str, Any]:
        values = {"status": str(song.get("status", "draft"))}
        if song.get("id"):
            values["song_id"] = str(song["id"])
        return self.store.create_song(
            str(song["title"]),
            str(song.get("created_by", "operator_local")),
            **values,
        )

    def save(self, song: Mapping[str, Any], expected_revision: int) -> Mapping[str, Any]:
        current = self.get(str(song["id"]))
        if current is None:
            raise KeyError(song["id"])
        if int(current.get("revision", 0)) != expected_revision:
            raise RuntimeError("revision_conflict")
        if not hasattr(self.store, "engine"):
            values = {
                key: song[key]
                for key in (
                    "title",
                    "status",
                    "active_version_id",
                    "source_root",
                    "relative_path",
                    "size_bytes",
                    "content_hash",
                    "media_type",
                    "media_metadata",
                )
                if key in song
            }
            with getattr(self.store, "lock", _NullContext()):
                row = self.store.songs[str(song["id"])]
                row.update(values)
                row["revision"] = expected_revision + 1
                row["updated_at"] = datetime.now(UTC).isoformat()
                return row
        values = {key: song[key] for key in ("title", "status", "active_version_id") if key in song}
        values.update(revision=expected_revision + 1)
        with self.store.engine.begin() as conn:
            result = conn.execute(
                update(self.store.songs)
                .where(
                    self.store.songs.c.id == str(song["id"]),
                    self.store.songs.c.revision == expected_revision,
                )
                .values(**values)
            )
            if result.rowcount != 1:
                raise RuntimeError("revision_conflict")
        return self.get(str(song["id"])) or {}

    def list_page(
        self,
        *,
        after: str | None = None,
        limit: int = 50,
        query: str | None = None,
        status: str | None = None,
    ):
        return self.store.list_songs(limit=limit, cursor=after, query=query, status=status)


__all__ = ["SongRepository"]


class _NullContext:
    def __enter__(self) -> _NullContext:
        return self

    def __exit__(self, *_args: object) -> None:
        return None
