from __future__ import annotations

from datetime import UTC, datetime, timedelta

from adapters.storage import PRIMARY, FilesystemObjectStore
from burmese_music.application import LibraryService
from burmese_music.persistence import InMemoryLibraryRepository


def _service(tmp_path):
    now = datetime(2026, 1, 1, tzinfo=UTC)
    store = FilesystemObjectStore(tmp_path / "objects", clock=lambda: now)
    repository = InMemoryLibraryRepository()
    service = LibraryService(
        repository,
        data_dir=tmp_path / "data",
        source_root=tmp_path / "music",
        object_store=store,
    )
    return service, repository, store, now


def test_orphan_scan_approval_and_cleanup_are_hash_bound(tmp_path):
    service, repository, store, now = _service(tmp_path)
    store.put(PRIMARY.name, "assets/orphan.bin", b"orphan")
    inventory = service.scan_orphans(now=now + timedelta(days=2))
    assert inventory["candidates"][0]["key"] == "assets/orphan.bin"

    approval = service.approve_orphan_inventory(
        inventory,
        approved_by="operator_local",
        actor_role="admin",
        now=now + timedelta(days=2),
    )
    dry_run = service.cleanup_orphan_inventory(
        inventory,
        approval,
        operator_id="operator_local",
        actor_role="admin",
        dry_run=True,
        now=now + timedelta(days=2),
    )
    assert dry_run["candidate_count"] == 1
    assert dry_run["deleted_count"] == 0
    assert store.exists(PRIMARY.name, "assets/orphan.bin")

    cleaned = service.cleanup_orphan_inventory(
        inventory,
        approval,
        operator_id="operator_local",
        actor_role="admin",
        dry_run=False,
        now=now + timedelta(days=2),
    )
    assert cleaned["deleted_count"] == 1
    assert not store.exists(PRIMARY.name, "assets/orphan.bin")
    assert any(row["action"] == "storage.orphan_cleanup" for row in repository.audit_events)


def test_orphan_inventory_excludes_durable_asset_reference(tmp_path):
    service, _repository, store, now = _service(tmp_path)
    data = b"referenced"
    uri = store.put(PRIMARY.name, "assets/referenced.bin", data)
    service.repository.create_asset(
        asset_id="asset_referenced",
        kind="audio.source",
        object_uri=uri,
        content_hash=__import__("hashlib").sha256(data).hexdigest(),
        size_bytes=len(data),
        media_type="audio/wav",
        operator_id="operator_local",
    )
    inventory = service.scan_orphans(now=now + timedelta(days=2))
    assert inventory["candidates"] == []
