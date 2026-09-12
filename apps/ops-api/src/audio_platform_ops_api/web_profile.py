"""Same-origin production web profile for the operator console.

The long-running internal profile must not depend on `vite dev`. When
`AUDIO_PLATFORM_WEB_DIST_DIR` names an `apps/ops-web` build, this module
mounts it on the same FastAPI origin as the API: `/` and every client-side
route answer `index.html`, while `/api/**` keeps its JSON contract and the
framework routes (`/docs`, `/openapi.json`) stay reachable.

Cache headers follow the Vite build contract: content-hashed files under
`/assets/**` are immutable for one year; everything else (index.html, root
files like favicons) is revalidated on every load (`no-store`).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response

# Requests that must never fall through to the SPA; answering an unknown API
# path with index.html would hide API 404s from clients.  The catch-all route
# captures path without the leading slash, so the prefixes are slashless.
_SPA_EXCLUDED_PREFIXES = ("api", "docs", "redoc", "openapi.json")
# The prefix mounted below; the request-context middleware quotes keep this
# shared constant instead of duplicating the literal.
WEB_ASSETS_PREFIX = "/assets/"

_IMMUTABLE_ASSET_HEADERS = {"Cache-Control": "public, max-age=31536000, immutable"}
_REVALIDATE_HEADERS = {"Cache-Control": "no-store"}


def install_web_profile(app: FastAPI, dist_dir: Path) -> None:
    """Serve `dist_dir` behind the same origin as the API.

    Fails fast (ValueError) when the directory is not an ops-web build, so a
    misconfigured production profile is never silently API-only.
    """
    dist_dir = dist_dir.expanduser().resolve()
    assets_dir = dist_dir / "assets"
    index = dist_dir / "index.html"
    if not index.is_file():
        raise ValueError(
            "AUDIO_PLATFORM_WEB_DIST_DIR does not contain index.html; "
            "run `pnpm --dir apps/ops-web build` first"
        )

    @app.get(f"{WEB_ASSETS_PREFIX}{{name:path}}", include_in_schema=False)
    async def asset(name: str) -> Response:
        file = (assets_dir / Path(name)).resolve()
        if assets_dir not in file.parents or not file.is_file():
            raise HTTPException(status_code=404, detail="asset does not exist")
        return FileResponse(file, headers=_IMMUTABLE_ASSET_HEADERS)

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> Response:
        if path.startswith(_SPA_EXCLUDED_PREFIXES):
            raise HTTPException(status_code=404, detail="route does not exist")
        candidate = (dist_dir / path).resolve()
        # Reject anything that resolves outside the build directory outright;
        # silently serving index.html for `..` paths hides operator mistakes.
        if candidate != dist_dir and dist_dir not in candidate.parents:
            raise HTTPException(status_code=404, detail="route does not exist")
        if candidate.is_file():
            # Non-hashed root files (favicon, SVGs) are revalidated like HTML.
            return FileResponse(candidate, headers=_REVALIDATE_HEADERS)
        return FileResponse(index, headers=_REVALIDATE_HEADERS)
