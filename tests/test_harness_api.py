"""P0-09: the Harness registry application API and read models.

End-to-end over the real ops-api app (SQLite profile): transport -> use case
-> port/UoW -> scoped repository. Covered:

* list/detail for packages, versions, aliases and snapshots (read models);
* compile -> write-once snapshot stored (P0-04 compiler through the API);
* resolve -> immutable pin (P0-05 resolve-once);
* promote alias with guard: success, lifecycle-inappropriate target, stale
  CAS revision, unknown target, cross-package target; every accepted move
  leaves exactly one append-only audit row (atomically committed);
* the HTTP error mapping of the harness taxonomy;
* the OpenAPI snapshot gate (no drift) and the layering acceptance criteria
  (the harness route module never imports repositories/persistence nor the
  LibraryService surface).
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from audio_harness import contracts as hc
from audio_platform_ops_api.app import build_app
from audio_platform_ops_api.dependencies import build_test_container
from audio_platform_ops_api.settings import Settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "t" * 32
PKG = "audio.source-inspection"
UTC = "2026-09-11T12:00:00+00:00"
LATER = "2026-09-12T12:00:00+00:00"

HEADERS = {"Authorization": f"Bearer {TOKEN}"}


# ------------------------------------------------------------- fixtures


@pytest.fixture
def client(tmp_path: Path) -> tuple[TestClient, Any]:
    settings = Settings(
        database_url=f"sqlite:///{(tmp_path / 'harness_api.db').as_posix()}",
        dev_token=TOKEN,
        data_dir=tmp_path / "data",
        music_root=tmp_path / "music",
    )
    container = build_test_container(settings)
    container.harness.store.create_schema()
    app = build_app(container.settings, container)
    with TestClient(app) as test_client:
        yield test_client, container


def a_package(package_id: str = PKG) -> hc.HarnessPackage:
    return hc.HarnessPackage(
        package_id=package_id,
        display_name="Source Inspection",
        description="Recording source quality inspection.",
        depends_on=(),
        created_at=UTC,
        updated_at=UTC,
    )


def a_version(
    version: str = "1.0.0",
    *,
    status: hc.LifecycleStatus = hc.LifecycleStatus.ACTIVE,
    package_id: str = PKG,
    created_at: str = UTC,
) -> hc.HarnessVersion:
    return hc.HarnessVersion(
        package_id=package_id,
        version=version,
        status=status,
        execution_mode=hc.ExecutionMode.ASSISTED,
        risk_level=hc.RiskLevel.LOW,
        primitive_ids=(f"{package_id}.technique.headroom-check",),
        created_at=created_at,
        created_by="author",
    )


def a_snapshot_payload(snapshot_id: str, version: str = "1.0.0") -> hc.HarnessSnapshot:
    resolved = hc.ResolvedPrimitive(
        primitive_id=f"{PKG}.technique.headroom-check",
        kind=hc.PrimitiveKind.TECHNIQUE,
        name="Headroom check",
        authority=hc.Authority.SUGGESTION,
        risk_level=hc.RiskLevel.LOW,
        goal="Verify recording headroom before processing.",
    )
    return hc.HarnessSnapshot(
        snapshot_id=snapshot_id,
        package_id=PKG,
        version_id=f"{PKG}@{version}",
        compiler_version="audio-harness/0.1.0",
        compiled_at=UTC,
        primitives=(resolved,),
        rules=(),
        required_tools=(),
    )


def seed_registry(
    container: Any,
    *,
    versions: tuple[hc.HarnessVersion, ...],
    snapshots: tuple[hc.HarnessSnapshot, ...] = (),
    aliases: tuple[tuple[hc.AliasKind, str], ...] = (),
) -> None:
    """Seed durable registry truth through the application's bound ports."""
    with container.harness.unit_of_work() as uow:
        uow.packages.add(a_package())
        for version in versions:
            uow.versions.add(version)
        for snapshot in snapshots:
            uow.snapshots.add(snapshot)
        for kind, target in aliases:
            uow.aliases.set(
                hc.HarnessAlias(
                    package_id=PKG,
                    alias=kind,
                    version_id=target,
                    updated_at=UTC,
                    updated_by="release-manager",
                ),
                expected_revision=0,
            )
        uow.commit()


def seed_active_release(container: Any) -> None:
    seed_registry(
        container,
        versions=(a_version("1.0.0"),),
        snapshots=(a_snapshot_payload("hsnap-seed-0001"),),
        aliases=((hc.AliasKind.ACTIVE, f"{PKG}@1.0.0"),),
    )


def soft_primitive_payload(primitive_id: str) -> dict[str, Any]:
    """A minimal compilable authoring primitive payload (soft authority)."""
    return hc.to_payload(
        hc.HarnessPrimitive(
            primitive_id=primitive_id,
            kind=hc.PrimitiveKind.TECHNIQUE,
            name=primitive_id.rsplit(".", 1)[-1],
            authority=hc.Authority.SUGGESTION,
            risk_level=hc.RiskLevel.LOW,
            status=hc.LifecycleStatus.ACTIVE,
            goal="Verify recording headroom before processing.",
            created_at=UTC,
            updated_at=UTC,
        )
    )


def compile_body(snapshot_id: str, *, primitives: list[dict[str, Any]] | None = None) -> dict:
    if primitives is None:
        primitives = [soft_primitive_payload(f"{PKG}.technique.headroom-check")]
    return {
        "snapshot_id": snapshot_id,
        "primitives": primitives,
        "rules": [],
        "required_tools": [],
        "compiled_at": LATER,
    }


# ------------------------------------------------------- list / detail


def test_package_list_and_detail_use_the_registry_read_model(client: Any) -> None:
    http, container = client
    seed_active_release(container)
    listed = http.get("/api/harness/packages", headers=HEADERS)
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert [entry["package"]["package_id"] for entry in items] == [PKG]
    entry = items[0]
    assert entry["package"]["depends_on"] == []
    assert [version["version_id"] for version in entry["versions"]] == [f"{PKG}@1.0.0"]
    assert entry["aliases"][0]["alias"] == "active"

    detail = http.get(f"/api/harness/packages/{PKG}", headers=HEADERS)
    assert detail.status_code == 200
    assert detail.json()["package"]["display_name"] == "Source Inspection"
    assert http.get("/api/harness/packages/audio.nope", headers=HEADERS).status_code == 404


def test_version_list_and_detail_carry_the_latest_snapshot_pin(client: Any) -> None:
    http, container = client
    seed_active_release(container)
    listed = http.get(f"/api/harness/packages/{PKG}/versions", headers=HEADERS)
    assert listed.status_code == 200
    versions = listed.json()["items"]
    assert versions[0]["primitive_ids"] == [f"{PKG}.technique.headroom-check"]
    assert versions[0]["latest_snapshot"]["snapshot_id"] == "hsnap-seed-0001"
    assert len(versions[0]["latest_snapshot"]["content_hash"]) == 64

    detail = http.get(f"/api/harness/packages/{PKG}/versions/1.0.0", headers=HEADERS)
    assert detail.status_code == 200
    assert detail.json()["latest_snapshot"]["compiled_at"] == UTC
    assert (
        http.get(f"/api/harness/packages/{PKG}/versions/9.9.9", headers=HEADERS).status_code == 404
    )
    assert http.get("/api/harness/packages/audio.nope/versions", headers=HEADERS).status_code == 404


def test_alias_list_and_detail_expose_the_resolution_view(client: Any) -> None:
    http, container = client
    seed_active_release(container)
    listed = http.get(f"/api/harness/packages/{PKG}/aliases", headers=HEADERS)
    assert listed.status_code == 200
    assert listed.json()["items"] == [
        {
            "package_id": PKG,
            "alias": "active",
            "version_id": f"{PKG}@1.0.0",
            "revision": 1,
            "updated_at": UTC,
            "updated_by": "release-manager",
        }
    ]

    detail = http.get(f"/api/harness/packages/{PKG}/aliases/active", headers=HEADERS)
    assert detail.status_code == 200
    resolved = detail.json()
    # the single-JOIN read model carries the target's runtime columns
    assert resolved["status"] == "active"
    assert resolved["execution_mode"] == "assisted"
    assert resolved["risk_level"] == "low"
    assert (
        http.get(f"/api/harness/packages/{PKG}/aliases/shadow", headers=HEADERS).status_code == 404
    )


def test_snapshot_list_and_detail(client: Any) -> None:
    http, container = client
    seed_active_release(container)
    listed = http.get(f"/api/harness/packages/{PKG}/snapshots", headers=HEADERS)
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [item["snapshot_id"] for item in items] == ["hsnap-seed-0001"]
    assert "payload" not in items[0]

    detail = http.get("/api/harness/snapshots/hsnap-seed-0001", headers=HEADERS)
    assert detail.status_code == 200
    body = detail.json()
    assert body["payload"]["schema"] == "apx.harness.snapshot/v1"
    assert body["payload"]["content_hash"] == body["content_hash"]
    assert http.get("/api/harness/snapshots/hsnap-nope", headers=HEADERS).status_code == 404


# --------------------------------------------------------------- compile


def test_compile_stores_a_write_once_snapshot(client: Any) -> None:
    http, container = client
    seed_registry(container, versions=(a_version("1.0.0"),))
    response = http.post(
        f"/api/harness/packages/{PKG}/versions/1.0.0/compile",
        json=compile_body("hsnap-api-0001"),
        headers={**HEADERS, "Idempotency-Key": "compile-1"},
    )
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["snapshot_id"] == "hsnap-api-0001"
    assert receipt["version_id"] == f"{PKG}@1.0.0"
    assert receipt["primitives"] == [f"{PKG}.technique.headroom-check"]
    assert len(receipt["content_hash"]) == 64

    # the snapshot is durable and becomes the version's latest pin
    stored = http.get("/api/harness/snapshots/hsnap-api-0001", headers=HEADERS)
    assert stored.status_code == 200
    assert stored.json()["content_hash"] == receipt["content_hash"]
    version = http.get(f"/api/harness/packages/{PKG}/versions/1.0.0", headers=HEADERS)
    assert version.json()["latest_snapshot"]["snapshot_id"] == "hsnap-api-0001"

    # re-compiling identical content under the same id is idempotent
    replay = http.post(
        f"/api/harness/packages/{PKG}/versions/1.0.0/compile",
        json=compile_body("hsnap-api-0001"),
        headers={**HEADERS, "Idempotency-Key": "compile-1"},
    )
    assert replay.status_code == 200
    assert replay.json()["content_hash"] == receipt["content_hash"]


def test_compile_rejections_map_to_http_errors(client: Any) -> None:
    http, container = client
    seed_registry(container, versions=(a_version("1.0.0"),))

    unknown_package = http.post(
        "/api/harness/packages/audio.nope/versions/1.0.0/compile",
        json=compile_body("hsnap-api-x"),
        headers={**HEADERS, "Idempotency-Key": "c-1"},
    )
    assert unknown_package.status_code == 404
    assert unknown_package.json()["error"]["code"] == "not_found"

    unknown_version = http.post(
        f"/api/harness/packages/{PKG}/versions/9.9.9/compile",
        json=compile_body("hsnap-api-x"),
        headers={**HEADERS, "Idempotency-Key": "c-2"},
    )
    assert unknown_version.status_code == 404

    # a payload that is not a frozen primitive contract is invalid_request
    malformed = http.post(
        f"/api/harness/packages/{PKG}/versions/1.0.0/compile",
        json=compile_body("hsnap-api-x", primitives=[{"schema": "apx.harness.primitive/v9"}]),
        headers={**HEADERS, "Idempotency-Key": "c-3"},
    )
    assert malformed.status_code == 400
    assert malformed.json()["error"]["code"] == "invalid_request"

    # compiler policy: the released version references an unknown primitive
    policy = http.post(
        f"/api/harness/packages/{PKG}/versions/1.0.0/compile",
        json=compile_body("hsnap-api-x", primitives=[]),
        headers={**HEADERS, "Idempotency-Key": "c-4"},
    )
    assert policy.status_code == 422
    assert policy.json()["error"]["code"] == "compile_rejected"

    # idempotency key is part of the mutating-transport contract
    missing_key = http.post(
        f"/api/harness/packages/{PKG}/versions/1.0.0/compile",
        json=compile_body("hsnap-api-y"),
        headers=HEADERS,
    )
    assert missing_key.status_code == 400


# --------------------------------------------------------------- resolve


def test_resolve_returns_an_immutable_pin(client: Any) -> None:
    http, container = client
    seed_active_release(container)
    response = http.get(f"/api/harness/packages/{PKG}/aliases/active/resolve", headers=HEADERS)
    assert response.status_code == 200, response.text
    pin = response.json()
    assert pin["package_id"] == PKG
    assert pin["alias"] == "active"
    assert pin["alias_revision"] == 1
    assert pin["version_id"] == f"{PKG}@1.0.0"
    assert pin["snapshot_id"] == "hsnap-seed-0001"
    assert len(pin["content_hash"]) == 64
    assert pin["execution_mode"] == "assisted"
    assert pin["risk_level"] == "low"
    assert pin["resolved_at"]

    unknown = http.get(f"/api/harness/packages/{PKG}/aliases/shadow/resolve", headers=HEADERS)
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "unknown_alias"

    # resolve is read-only: the registry is unchanged
    entry = http.get(f"/api/harness/packages/{PKG}/aliases/active", headers=HEADERS)
    assert entry.json()["revision"] == 1


def test_resolve_without_a_compiled_snapshot_fails_closed(client: Any) -> None:
    http, container = client
    seed_registry(
        container,
        versions=(a_version("1.0.0"),),
        aliases=((hc.AliasKind.ACTIVE, f"{PKG}@1.0.0"),),
    )
    response = http.get(f"/api/harness/packages/{PKG}/aliases/active/resolve", headers=HEADERS)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "missing_snapshot"


# --------------------------------------------------------------- promote


def _promote(http: TestClient, alias: str, body: dict, key: str) -> Any:
    return http.post(
        f"/api/harness/packages/{PKG}/aliases/{alias}",
        json=body,
        headers={**HEADERS, "Idempotency-Key": key},
    )


def test_promote_moves_alias_with_guard_and_audits(client: Any) -> None:
    http, container = client
    seed_registry(
        container,
        versions=(
            a_version("1.0.0"),
            # REVIEWED fits the candidate alias kind (pre-promotion stage)
            a_version("1.1.0", status=hc.LifecycleStatus.REVIEWED, created_at=LATER),
            a_version("1.2.0", created_at=LATER),
        ),
        snapshots=(
            a_snapshot_payload("hsnap-seed-0001", "1.0.0"),
            a_snapshot_payload("hsnap-seed-0002", "1.1.0"),
            a_snapshot_payload("hsnap-seed-0003", "1.2.0"),
        ),
        aliases=((hc.AliasKind.ACTIVE, f"{PKG}@1.0.0"),),
    )

    created = _promote(
        http, "candidate", {"version_id": f"{PKG}@1.1.0", "expected_revision": 0}, "p-create"
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["package_id"] == PKG
    assert body["alias"] == "candidate"
    assert body["version_id"] == f"{PKG}@1.1.0"
    assert body["revision"] == 1
    assert body["updated_by"] == "operator_local"

    moved = _promote(
        http, "active", {"version_id": f"{PKG}@1.2.0", "expected_revision": 1}, "p-move"
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["revision"] == 2
    assert moved.json()["version_id"] == f"{PKG}@1.2.0"

    # the moves are audited (creation from None, then the guarded move; the
    # seeded initial active pointer predates the audit surface)
    audit = http.get(f"/api/harness/packages/{PKG}/aliases/active/audit", headers=HEADERS)
    assert audit.status_code == 200
    entries = audit.json()["items"]
    assert [(e["from_version_id"], e["to_version_id"], e["revision"]) for e in entries] == [
        (f"{PKG}@1.0.0", f"{PKG}@1.2.0", 2),
    ]
    assert entries[-1]["updated_by"] == "operator_local"
    candidate_audit = http.get(
        f"/api/harness/packages/{PKG}/aliases/candidate/audit", headers=HEADERS
    )
    assert [
        (e["from_version_id"], e["to_version_id"], e["revision"])
        for e in candidate_audit.json()["items"]
    ] == [(None, f"{PKG}@1.1.0", 1)]

    # resolve now pins the moved target
    pin = http.get(f"/api/harness/packages/{PKG}/aliases/active/resolve", headers=HEADERS)
    assert pin.json()["snapshot_id"] == "hsnap-seed-0003"
    assert pin.json()["alias_revision"] == 2

    # an audit history without moves is an empty page, not an error
    empty = http.get(f"/api/harness/packages/{PKG}/aliases/shadow/audit", headers=HEADERS)
    assert empty.status_code == 200
    assert empty.json()["items"] == []


def test_promote_rejects_lifecycle_inappropriate_target(client: Any) -> None:
    http, container = client
    seed_registry(
        container,
        versions=(
            a_version("1.0.0"),
            a_version("1.1.0", status=hc.LifecycleStatus.SHADOW, created_at=LATER),
        ),
        aliases=((hc.AliasKind.ACTIVE, f"{PKG}@1.0.0"),),
    )
    response = _promote(
        http, "active", {"version_id": f"{PKG}@1.1.0", "expected_revision": 1}, "p-bad"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "unresolvable_version"
    # a losing move leaves no audit row
    audit = http.get(f"/api/harness/packages/{PKG}/aliases/active/audit", headers=HEADERS)
    assert audit.json()["items"] == []


def test_promote_rejects_stale_revision(client: Any) -> None:
    http, container = client
    seed_registry(
        container,
        versions=(a_version("1.0.0"),),
        aliases=((hc.AliasKind.ACTIVE, f"{PKG}@1.0.0"),),
    )
    response = _promote(
        http, "active", {"version_id": f"{PKG}@1.0.0", "expected_revision": 7}, "p-stale"
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "alias_revision_conflict"
    audit = http.get(f"/api/harness/packages/{PKG}/aliases/active/audit", headers=HEADERS)
    assert audit.json()["items"] == []


def test_promote_rejects_unknown_and_cross_package_targets(client: Any) -> None:
    http, container = client
    other = "audio.mastering"
    with container.harness.unit_of_work() as uow:
        uow.packages.add(a_package(other))
        uow.versions.add(a_version("1.0.0", package_id=other))
        uow.packages.add(a_package())
        uow.versions.add(a_version("1.0.0"))
        uow.commit()

    unknown = _promote(
        http, "active", {"version_id": f"{PKG}@7.7.7", "expected_revision": 0}, "p-unknown"
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"

    cross_package = _promote(
        http, "active", {"version_id": f"{other}@1.0.0", "expected_revision": 0}, "p-cross"
    )
    assert cross_package.status_code == 400
    assert cross_package.json()["error"]["code"] == "invalid_request"


def test_promote_requires_authentication_and_idempotency_key(client: Any) -> None:
    http, container = client
    seed_registry(container, versions=(a_version("1.0.0"),))
    no_key = http.post(
        f"/api/harness/packages/{PKG}/aliases/active",
        json={"version_id": f"{PKG}@1.0.0", "expected_revision": 0},
        headers=HEADERS,
    )
    assert no_key.status_code == 400  # Idempotency-Key is required

    unauthenticated = http.post(
        f"/api/harness/packages/{PKG}/aliases/active",
        json={"version_id": f"{PKG}@1.0.0", "expected_revision": 0},
        headers={"Idempotency-Key": "p-noauth"},
    )
    assert unauthenticated.status_code == 401


# ------------------------------------------------------- transport gates


def test_error_envelope_shape(client: Any) -> None:
    http, _container = client
    response = http.get("/api/harness/packages/audio.nope", headers=HEADERS)
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"]
    assert "request_id" in body["error"]


def test_harness_routes_require_authentication(client: Any) -> None:
    http, _container = client
    assert http.get("/api/harness/packages").status_code == 401


def test_openapi_snapshot_has_no_drift() -> None:
    """The checked-in snapshot must describe the app: the same gate
    ``scripts/codex-check.sh`` runs (``scripts/check_ops_openapi.py``), as a
    pytest so the focused suite fails on drift."""

    result = subprocess.run(
        [sys.executable, "scripts/check_ops_openapi.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_transport_layering_acceptance_criteria() -> None:
    """Acceptance: transport never imports repositories/persistence and never
    reaches the LibraryService locator (AST import gate over the harness
    route module)."""

    route_path = ROOT / "apps/ops-api/src/audio_platform_ops_api/routes/harness.py"
    tree = ast.parse(route_path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module)
            names.update(alias.name for alias in node.names)
    referenced = modules | names
    banned = {
        name
        for name in referenced
        if name.split(".")[0] in {"sqlalchemy", "audio_harness", "burmese_music"}
        or "persistence" in name
        or name == "LibraryService"
    }
    assert not banned, f"harness routes must stay transport-only: {sorted(banned)}"
    assert any(name.endswith("application.harness") for name in modules), (
        "harness routes must go through the application use cases"
    )


def test_alias_kinds_are_path_validated(client: Any) -> None:
    http, _container = client
    response = http.get(f"/api/harness/packages/{PKG}/aliases/latest", headers=HEADERS)
    assert response.status_code == 400  # RequestValidationError -> invalid_request
    assert response.json()["error"]["code"] == "invalid_request"
