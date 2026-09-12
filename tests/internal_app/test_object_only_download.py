from __future__ import annotations

import hashlib

from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings
from fastapi.testclient import TestClient


def test_download_reads_object_uri_when_source_path_is_not_available(tmp_path):
    token = "t" * 32
    settings = Settings(
        database_url="sqlite://",
        dev_token=token,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    song = container.service.create_song("Object-only", "operator_local")
    payload = b"object-only-audio"
    digest = hashlib.sha256(payload).hexdigest()
    uri = container.service.object_store.put(
        "primary", f"assets/sha256/{digest[:2]}/{digest}", payload, media_type="audio/wav"
    )
    asset = container.repository.create_asset(
        asset_id="asset_" + digest[:32],
        kind="audio.source",
        object_uri=uri,
        content_hash=digest,
        size_bytes=len(payload),
        media_type="audio/wav",
        sample_rate_hz=None,
        frame_count=None,
        source_path=None,
        metadata={},
        operator_id="operator_local",
    )
    container.repository.create_version(
        song_id=song["id"],
        asset_id=asset["id"],
        role="audio.source",
        operator_id="operator_local",
    )

    client = TestClient(build_app(container.settings, container))
    with client:
        response = client.get(
            f"/api/assets/{asset['id']}/download",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 200, response.text
    assert response.content == payload
    assert response.headers["content-type"].startswith("audio/wav")
