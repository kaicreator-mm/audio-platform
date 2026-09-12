"""Smoke and safety tests for the same-origin production web profile.

`install_web_profile` mounts a built `apps/ops-web` dist behind the API
origin.  The `with client:` blocks start the real app (lifespan, container
startup), so these are start-and-inspect smoke tests of the built profile
rather than route-only unit checks.
"""

from __future__ import annotations

import pytest
from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings
from fastapi.testclient import TestClient

TOKEN = "t" * 32

INDEX_HTML = """<!doctype html>
<html lang="en">
<head><title>Operator Console</title></head>
<body><div id="root">built</div><script type="module" src="/assets/index-abc123.js"></script></body>
</html>
"""
ASSET_JS = "console.log('built-asset');\n"
FAVICON = "<svg xmlns='http://www.w3.org/2000/svg'/>"


def _built_dist(tmp_path) -> object:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text(INDEX_HTML, encoding="utf-8", newline="")
    (assets / "index-abc123.js").write_bytes(ASSET_JS.encode())
    (dist / "favicon.svg").write_text(FAVICON, encoding="utf-8", newline="")
    return dist


def _client(tmp_path, dist=None):
    settings = Settings(
        database_url="sqlite://",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
        web_dist_dir=dist if dist is not None else _built_dist(tmp_path),
    )
    container = build_test_container(settings)
    return TestClient(build_app(container.settings, container))


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def test_root_serves_the_built_index_with_revalidate_headers(tmp_path):
    with _client(tmp_path) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert "built" in response.text
        assert "index-abc123.js" in response.text
        # index.html is revalidated on every load; only hashed assets are long-lived.
        assert response.headers["cache-control"] == "no-store"


def test_hashed_assets_are_immutable_for_one_year(tmp_path):
    with _client(tmp_path) as client:
        response = client.get("/assets/index-abc123.js")
        assert response.status_code == 200
        assert response.text == ASSET_JS
        assert response.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_client_side_routes_fall_back_to_index_html(tmp_path):
    with _client(tmp_path) as client:
        for path in ("/songs/song-1", "/jobs/job-9", "/versions/version-3"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/html")


def test_api_and_framework_routes_never_fall_through_to_the_spa(tmp_path):
    with _client(tmp_path) as client:
        assert client.get("/api/status").json()["status"] == "ok"
        # The smoke test starts the built profile and checks an API health route.
        health = client.get("/api/system/health", headers=_auth())
        assert health.status_code == 200
        assert health.json()["status"] in {"ready", "degraded"}
        assert client.get("/docs").status_code == 200
        unknown = client.get("/api/nonexistent")
        assert unknown.status_code == 404
        assert unknown.headers["content-type"].startswith("application/json")
        assert "message" in unknown.json()["error"]


def test_missing_build_fails_fast_with_guidance(tmp_path):
    settings = Settings(
        database_url="sqlite://",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
        web_dist_dir=tmp_path / "empty-dist",
    )
    container = build_test_container(settings)
    with pytest.raises(ValueError, match="index.html"):
        build_app(container.settings, container)


def test_path_traversal_outside_dist_is_rejected(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("outside-dist", encoding="utf-8")
    with _client(tmp_path) as client:
        for path in (
            "/assets/%2e%2e/index.html",
            "/assets/%2e%2e%2fsecret.txt",
            "/%2e%2e/secret.txt",
        ):
            response = client.get(path)
            assert response.status_code == 404, path
            assert "outside-dist" not in response.text
