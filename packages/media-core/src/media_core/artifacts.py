"""Analysis artifacts: computed blob and version link, kept apart.

Same lesson as Asset / VersionAsset. An artifact conflating "the computed
product" with "which version it belongs to" cannot be reused across versions,
even when input hash, producer and checkpoint are identical -- which is exactly
when reuse is most valuable.

So: ArtifactBlob is identified by its cache key; VersionArtifact links it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .canonical_data import content_hash
from .freezing import FrozenMapping, freeze_fields
from .names import qualified


@dataclass(frozen=True, slots=True)
class ArtifactBlob:
    """A computed product. Identity is the cache key; contents are frozen, so
    the key cannot drift away from the index that stores it."""

    id: str
    type: str
    producer: str
    model_checkpoint: str
    preprocessing_version: str
    input_audio_hash: str
    schema_version: str
    payload_uri: str
    payload_hash: str
    parameters: FrozenMapping | dict[str, Any] = field(default_factory=dict)
    created_at: str | None = None

    def __post_init__(self) -> None:
        qualified(self.type)
        freeze_fields(self, "parameters")

    @property
    def cache_key(self) -> str:
        """Uses the one shared encoder. Modules must not call json.dumps
        themselves -- two encoders means two hashes for the same content the
        first time an option diverges."""
        return content_hash(
            {
                "type": self.type,
                "producer": self.producer,
                "checkpoint": self.model_checkpoint,
                "preprocessing": self.preprocessing_version,
                "input": self.input_audio_hash,
                "params": self.parameters,
                "schema": self.schema_version,
            }
        )


@dataclass(frozen=True, slots=True)
class VersionArtifact:
    version_id: str
    artifact_id: str
    type: str


class ArtifactStore:
    """Reference implementation. Real one is PG + object storage."""

    def __init__(self) -> None:
        self._blobs: dict[str, ArtifactBlob] = {}  # cache_key -> blob
        self._by_id: dict[str, ArtifactBlob] = {}
        self._links: list[VersionArtifact] = []

    def put(self, blob: ArtifactBlob, version_id: str | None = None) -> ArtifactBlob:
        existing = self._blobs.get(blob.cache_key)
        stored = existing or blob
        self._blobs[stored.cache_key] = stored
        self._by_id[stored.id] = stored
        if version_id:
            self.link(version_id, stored)
        return stored

    def link(self, version_id: str, blob: ArtifactBlob) -> None:
        self._links.append(VersionArtifact(version_id, blob.id, blob.type))

    def get_by_key(self, cache_key: str) -> ArtifactBlob | None:
        return self._blobs.get(cache_key)

    def for_version(self, version_id: str, type_: str | None = None) -> list[ArtifactBlob]:
        ids = [
            link.artifact_id
            for link in self._links
            if link.version_id == version_id and (type_ is None or link.type == type_)
        ]
        return [self._by_id[i] for i in ids if i in self._by_id]

    def has(self, version_id: str, type_: str) -> bool:
        return bool(self.for_version(version_id, type_))
