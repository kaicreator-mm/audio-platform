from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, cast


class ArtifactRepository:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, artifact_id: str) -> Mapping[str, Any] | None:
        getter = getattr(self.store, "get_artifact", None)
        return cast(Mapping[str, Any] | None, getter(artifact_id)) if callable(getter) else None

    def add(
        self, artifact: Mapping[str, Any], version_links: Sequence[Mapping[str, Any]]
    ) -> Mapping[str, Any]:
        version_id = (
            str(version_links[0].get("version_id"))
            if version_links
            else str(artifact.get("version_id"))
        )
        result = artifact.get("result", artifact.get("result_json", {}))
        if isinstance(result, str):
            result = {"result_json": result}
        return self.store.create_analysis_artifact(
            version_id,
            result if isinstance(result, Mapping) else {},
            str(artifact.get("created_by", "operator_local")),
            payload_uri=artifact.get("payload_uri"),
            payload_hash=artifact.get("payload_hash"),
        )


__all__ = ["ArtifactRepository"]
