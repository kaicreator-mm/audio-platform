from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from adapters.storage import (
    CleanupSetChanged,
    FilesystemObjectStore,
    approve_inventory,
    artifact_key,
    asset_key,
    cleanup_orphans,
    inventory_orphans,
    upload_key,
)


def test_content_addressed_keys_reject_unsafe_values() -> None:
    digest = "a" * 64
    assert asset_key(digest) == f"assets/sha256/aa/{digest}"
    assert artifact_key(digest) == f"artifacts/sha256/aa/{digest}"
    assert upload_key("upload_123", digest) == f"uploads/upload_123/{digest}"
    with pytest.raises(ValueError):
        asset_key("A" * 64)
    with pytest.raises(ValueError):
        upload_key("../escape", digest)


def test_orphan_cleanup_is_exact_and_dry_run_by_default(tmp_path) -> None:
    now = datetime(2026, 1, 2, tzinfo=UTC)
    store = FilesystemObjectStore(tmp_path, clock=lambda: now - timedelta(days=2))
    old_hash = "b" * 64
    old_key = asset_key(old_hash)
    store.put("primary", old_key, b"old")
    inventory = inventory_orphans(store, now=now)
    assert [candidate.key for candidate in inventory.candidates] == [old_key]
    approval = approve_inventory(inventory, approved_by="operator_local", now=now)
    assert cleanup_orphans(store, inventory, approval, now=now) == ()
    assert store.exists("primary", old_key)
    audits = cleanup_orphans(store, inventory, approval, now=now, dry_run=False)
    assert len(audits) == 1
    assert not store.exists("primary", old_key)

    with pytest.raises(CleanupSetChanged):
        cleanup_orphans(
            store,
            inventory,
            approval,
            referenced_uris=(f"filesystem://primary/{old_key}",),
            now=now,
        )
