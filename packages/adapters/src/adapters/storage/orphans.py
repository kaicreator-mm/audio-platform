"""Explicit orphan inventory and approval-bound cleanup.

The object store owns bytes while PostgreSQL owns references.  This module is
intentionally callback-driven: the application supplies the current reference
URIs (assets, artifacts, uploads, jobs, and pilot manifests), so the adapter
never invents database semantics or opens a transaction itself.

Inventory is read-only.  Deletion is dry-run by default and requires an exact,
unexpired approval bound to the inventory hash and candidate set.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .base import (
    CleanupApprovalRequired,
    CleanupSetChanged,
    DeletionAudit,
    ManagedObjectStore,
    ObjectMetadata,
)

GRACE_PERIOD = timedelta(hours=24)
_INVENTORY_SCHEMA = "audio-platform.orphan-inventory/v1"
_APPROVAL_SCHEMA = "audio-platform.orphan-cleanup-approval/v1"


@dataclass(frozen=True, slots=True)
class OrphanObject:
    bucket: str
    key: str
    object_uri: str
    content_hash: str
    size_bytes: int
    created_at: str

    def identity(self) -> tuple[str, str, str]:
        return (self.bucket, self.key, self.content_hash)

    def as_dict(self) -> dict[str, Any]:
        return {
            "bucket": self.bucket,
            "key": self.key,
            "object_uri": self.object_uri,
            "content_hash": self.content_hash,
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
        }


@dataclass(frozen=True, slots=True)
class OrphanInventory:
    created_at: str
    grace_period_seconds: int
    candidates: tuple[OrphanObject, ...]
    inventory_sha256: str
    schema: str = _INVENTORY_SCHEMA

    def candidate_set(self) -> tuple[tuple[str, str, str], ...]:
        return tuple(item.identity() for item in self.candidates)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "created_at": self.created_at,
            "grace_period_seconds": self.grace_period_seconds,
            "candidates": [item.as_dict() for item in self.candidates],
            "inventory_sha256": self.inventory_sha256,
        }


@dataclass(frozen=True, slots=True)
class CleanupApproval:
    approval_id: str
    inventory_sha256: str
    approved_at: str
    expires_at: str
    approved_by: str
    candidate_set: tuple[tuple[str, str, str], ...]
    schema: str = _APPROVAL_SCHEMA

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "approval_id": self.approval_id,
            "inventory_sha256": self.inventory_sha256,
            "approved_at": self.approved_at,
            "expires_at": self.expires_at,
            "approved_by": self.approved_by,
            "candidate_set": [list(item) for item in self.candidate_set],
        }


def inventory_orphans(
    store: ManagedObjectStore,
    *,
    referenced_uris: Iterable[str] = (),
    now: datetime | None = None,
    grace_period: timedelta = GRACE_PERIOD,
) -> OrphanInventory:
    """Build a deterministic read-only inventory of true orphan objects.

    ``referenced_uris`` should be the union of every durable reference.  Keys
    under the ingestion ``uploads/`` prefix are always excluded because their
    multipart/session state may be in flight even when the database snapshot
    is momentarily stale.
    """

    if grace_period.total_seconds() <= 0:
        raise ValueError("grace period must be positive")
    current = _utc(now or datetime.now(UTC))
    references = {str(uri) for uri in referenced_uris}
    candidates: list[OrphanObject] = []
    for metadata in _iter_objects(store):
        parsed = _parse_uri(metadata.uri)
        if parsed is None:
            continue
        bucket, key = parsed
        if metadata.uri in references or f"{bucket}/{key}" in references:
            continue
        if key.startswith("uploads/"):
            continue
        if not metadata.created_at:
            continue
        try:
            created = _utc(datetime.fromisoformat(metadata.created_at))
        except ValueError:
            continue
        if current - created < grace_period:
            continue
        candidates.append(
            OrphanObject(
                bucket=bucket,
                key=key,
                object_uri=metadata.uri,
                content_hash=metadata.content_hash,
                size_bytes=metadata.size_bytes,
                created_at=created.isoformat(),
            )
        )
    candidates.sort(key=lambda item: item.identity())
    canonical = _canonical_candidates(candidates)
    digest = hashlib.sha256(canonical).hexdigest()
    return OrphanInventory(
        created_at=current.isoformat(),
        grace_period_seconds=int(grace_period.total_seconds()),
        candidates=tuple(candidates),
        inventory_sha256=digest,
    )


def approve_inventory(
    inventory: OrphanInventory,
    *,
    approved_by: str,
    now: datetime | None = None,
    ttl: timedelta = GRACE_PERIOD,
    actor_role: str = "admin",
) -> CleanupApproval:
    """Create the exact approval token an admin can later execute."""

    if actor_role != "admin":
        raise CleanupApprovalRequired("orphan cleanup approval requires an admin actor")
    if not approved_by or not _safe_identifier(approved_by):
        raise ValueError("approved_by must be a safe non-empty identifier")
    if ttl.total_seconds() <= 0:
        raise ValueError("approval ttl must be positive")
    approved_at = _utc(now or datetime.now(UTC))
    expires_at = approved_at + ttl
    approval_id = f"cleanup:{inventory.inventory_sha256}:{approved_at.isoformat()}"
    return CleanupApproval(
        approval_id=approval_id,
        inventory_sha256=inventory.inventory_sha256,
        approved_at=approved_at.isoformat(),
        expires_at=expires_at.isoformat(),
        approved_by=approved_by,
        candidate_set=inventory.candidate_set(),
    )


def cleanup_orphans(
    store: ManagedObjectStore,
    inventory: OrphanInventory,
    approval: CleanupApproval | None,
    *,
    referenced_uris: Iterable[str] = (),
    actor_role: str = "admin",
    now: datetime | None = None,
    dry_run: bool = True,
) -> tuple[DeletionAudit, ...]:
    """Delete exactly an approved candidate set, or return an empty dry-run.

    References are rechecked immediately before deletion.  Any change aborts
    the whole operation; callers can create a fresh inventory and approval.
    """

    if actor_role != "admin":
        raise CleanupApprovalRequired("orphan cleanup requires an admin actor")
    if approval is None:
        raise CleanupApprovalRequired("an exact orphan inventory approval is required")
    current = _utc(now or datetime.now(UTC))
    if approval.inventory_sha256 != inventory.inventory_sha256:
        raise CleanupSetChanged("approval is bound to a different inventory")
    if approval.candidate_set != inventory.candidate_set():
        raise CleanupSetChanged("approval candidate set does not match inventory")
    try:
        expires = _utc(datetime.fromisoformat(approval.expires_at))
    except ValueError as exc:
        raise CleanupApprovalRequired("approval expiry is invalid") from exc
    if current >= expires:
        raise CleanupApprovalRequired("orphan cleanup approval has expired")
    references = {str(uri) for uri in referenced_uris}
    if any(
        item.object_uri in references or f"{item.bucket}/{item.key}" in references
        for item in inventory.candidates
    ):
        raise CleanupSetChanged("a cleanup candidate gained a durable reference")
    if dry_run:
        return ()
    audits: list[DeletionAudit] = []
    for item in inventory.candidates:
        # Recheck both the exact object hash and references on each delete.  A
        # concurrent writer therefore fails closed instead of deleting a new
        # object that reused the same key.
        if item.object_uri in references or f"{item.bucket}/{item.key}" in references:
            raise CleanupSetChanged("a cleanup candidate gained a durable reference")
        current_metadata = store.head(item.bucket, item.key)
        if current_metadata.content_hash != item.content_hash:
            raise CleanupSetChanged("a cleanup candidate changed content")
        store.hard_delete(item.bucket, item.key)
        audits.append(
            DeletionAudit(
                bucket=item.bucket,
                key=item.key,
                object_uri=item.object_uri,
                object_hash=item.content_hash,
                deleted_at=current.isoformat(),
                reason="orphan_cleanup",
            )
        )
    return tuple(audits)


def _iter_objects(store: ManagedObjectStore) -> Iterable[ObjectMetadata]:
    listing = getattr(store, "_list_objects", None)
    if callable(listing):
        values = listing()
        if isinstance(values, Iterable):
            for value in values:
                if isinstance(value, ObjectMetadata):
                    yield value
        return
    # A mapped adapter delegates listing to its inner implementation.  This
    # fallback is intentionally private and read-only; S3/FS both implement
    # ``_list_objects`` in normal operation.
    inner = getattr(store, "inner", None)
    if inner is not None and inner is not store:
        yield from _iter_objects(inner)


def _canonical_candidates(candidates: Sequence[OrphanObject]) -> bytes:
    return json.dumps(
        [item.as_dict() for item in candidates],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _parse_uri(uri: str) -> tuple[str, str] | None:
    if not isinstance(uri, str) or "://" not in uri:
        return None
    scheme, remainder = uri.split("://", 1)
    if scheme not in {"filesystem", "s3"} or "/" not in remainder:
        return None
    bucket, key = remainder.split("/", 1)
    return (bucket, key) if bucket and key else None


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _safe_identifier(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}", value))


__all__ = [
    "CleanupApproval",
    "GRACE_PERIOD",
    "OrphanInventory",
    "OrphanObject",
    "approve_inventory",
    "cleanup_orphans",
    "inventory_orphans",
]
