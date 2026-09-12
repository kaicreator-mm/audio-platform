from __future__ import annotations

from pathlib import Path

from adapters.storage import BucketMappedObjectStore, FilesystemObjectStore
from audio_platform_ops_api.dependencies import build_object_store
from audio_platform_ops_api.settings import Settings
from pydantic import SecretStr


def test_development_composition_maps_logical_artifact_bucket_to_local_store(tmp_path: Path):
    settings = Settings(data_dir=tmp_path / "data", music_root=tmp_path / "music")
    store = build_object_store(settings)

    assert isinstance(store, BucketMappedObjectStore)
    assert isinstance(store.inner, FilesystemObjectStore)
    uri = store.put("artifacts", "peaks.json", b"{}", media_type="application/json")
    assert uri == "filesystem://artifacts/peaks.json"
    assert store.get("artifacts", "peaks.json") == b"{}"


def test_configured_s3_store_is_constructed_without_network_io(tmp_path: Path, monkeypatch):
    class FakeClient:
        pass

    from audio_platform_ops_api import dependencies

    monkeypatch.setattr(dependencies, "create_boto3_client", lambda **_: FakeClient())
    settings = Settings(
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
        s3_endpoint_url="http://127.0.0.1:8333",
        s3_access_key_id=SecretStr("access"),
        s3_secret_access_key=SecretStr("secret"),
    )
    store = build_object_store(settings)

    assert isinstance(store, BucketMappedObjectStore)
    assert store.mapping["primary"] == settings.s3_asset_bucket
    status = store.status()
    assert "secret" not in repr(status)
    assert status["backend"] == "s3-compatible"
