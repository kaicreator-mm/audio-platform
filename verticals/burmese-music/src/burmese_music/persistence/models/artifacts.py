from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AnalysisArtifact:
    id: str
    type: str
    producer: str
    input_audio_hash: str
    schema_version: str
    payload_uri: str
    payload_hash: str
    created_at: str = ""

    __tablename__ = "artifact_blobs"
