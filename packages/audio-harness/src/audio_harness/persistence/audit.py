"""Append-only alias audit log port and in-memory adapter (P0-05).

The registry stores only the CURRENT alias pointer; "who moved which alias
from what to when" is a separate, append-only audit concern. The port is
deliberately tiny -- audit is write-and-list, never update or delete -- so
any backend (in-memory, SQL table wired by P0-09) satisfies it the same way.

Audit entries describe REGISTRY-side history like alias revisions: they are
not contract payloads and never enter a snapshot content hash.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Protocol

from audio_harness.contracts import AliasKind
from audio_harness.contracts.vocabularies import coerce_enum


@dataclass(frozen=True)
class AliasAuditEntry:
    """One committed alias move (creation moves from ``None``)."""

    package_id: str
    alias: AliasKind
    from_version_id: str | None
    to_version_id: str
    revision: int
    updated_at: str
    updated_by: str

    def __post_init__(self) -> None:
        if not isinstance(self.package_id, str) or not self.package_id:
            raise ValueError("package_id must be a non-empty string")
        object.__setattr__(self, "alias", coerce_enum(AliasKind, self.alias, "alias kind"))
        if self.from_version_id is not None and not isinstance(self.from_version_id, str):
            raise ValueError("from_version_id must be a string or None")
        if not isinstance(self.to_version_id, str) or not self.to_version_id:
            raise ValueError("to_version_id must be a non-empty string")
        if not isinstance(self.revision, int) or self.revision < 1:
            raise ValueError("revision must be a positive integer")
        if not isinstance(self.updated_at, str) or not self.updated_at:
            raise ValueError("updated_at must be a non-empty string")
        if not isinstance(self.updated_by, str) or not self.updated_by:
            raise ValueError("updated_by must be a non-empty string")


class AliasAuditLog(Protocol):
    """Write-and-list audit surface; entries are immutable once appended."""

    def append(self, entry: AliasAuditEntry) -> None: ...

    def list_for_alias(self, package_id: str, alias: AliasKind) -> tuple[AliasAuditEntry, ...]: ...


class InMemoryAliasAuditLog:
    """Thread-safe in-memory audit log for tests and the offline profile."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: list[AliasAuditEntry] = []

    def append(self, entry: AliasAuditEntry) -> None:
        with self._lock:
            self._entries.append(entry)

    def list_for_alias(self, package_id: str, alias: AliasKind) -> tuple[AliasAuditEntry, ...]:
        kind = coerce_enum(AliasKind, alias, "alias kind")
        with self._lock:
            return tuple(
                entry
                for entry in self._entries
                if entry.package_id == package_id and entry.alias == kind
            )

    def list_all(self) -> tuple[AliasAuditEntry, ...]:
        with self._lock:
            return tuple(self._entries)


__all__ = [
    "AliasAuditEntry",
    "AliasAuditLog",
    "InMemoryAliasAuditLog",
]
