"""Authorization-neutral export intent over a version asset."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .library import LibraryService, NotFound


@dataclass(frozen=True, slots=True)
class AuthorizedExportIntent:
    asset_id: str
    operator_id: str
    disposition: str = "inline"
    expires_at: str | None = None


@dataclass(frozen=True, slots=True)
class ExportAsset:
    operator_id: str
    version_id: str
    asset_role: str = "audio.source"
    disposition: str = "inline"

    def execute(self, service: LibraryService) -> AuthorizedExportIntent:
        version = service.get_version(self.version_id)
        for link in version.get("asset_links", []):
            if link.get("role") == self.asset_role:
                asset = link.get("asset", {})
                return AuthorizedExportIntent(
                    asset_id=str(asset["id"]),
                    operator_id=self.operator_id,
                    disposition=self.disposition,
                )
        raise NotFound("asset role was not found")


def export_asset(service: LibraryService, **values: Any) -> AuthorizedExportIntent:
    return ExportAsset(**values).execute(service)


__all__ = ["AuthorizedExportIntent", "ExportAsset", "export_asset"]
