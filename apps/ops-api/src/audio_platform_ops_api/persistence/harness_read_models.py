"""Transport-neutral read models for the Harness registry (P0-03).

These builders replace per-record follow-up query trees with a bounded number
of bulk/JOIN queries (mirroring ``burmese_music.persistence.read_models``).
Read models may denormalize for display but never decide domain policy; the
resolve-once and pinning decisions stay with the application layer (P0-05).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Table, and_, select
from sqlalchemy.engine import Connection


def alias_resolution_view(
    connection: Connection,
    *,
    aliases: Table,
    versions: Table,
    package_id: str,
    alias: str,
) -> dict[str, Any] | None:
    """Resolve ``(package_id, alias)`` to its pinned version in ONE query.

    This is the exact read the P0-05 resolve-once use case performs: the
    alias row and the concrete version's runtime-relevant columns land in a
    single JOIN, so resolution never becomes an N+1 tree.
    """

    raw = connection.execute(
        select(
            aliases.c.version_id,
            aliases.c.revision,
            aliases.c.updated_at,
            aliases.c.updated_by,
            versions.c.status,
            versions.c.execution_mode,
            versions.c.risk_level,
        )
        .select_from(
            aliases.join(
                versions,
                and_(
                    versions.c.version_id == aliases.c.version_id,
                    versions.c.package_id == aliases.c.package_id,
                ),
            )
        )
        .where(aliases.c.package_id == package_id, aliases.c.alias == alias)
    ).first()
    if raw is None:
        return None
    return {
        "package_id": package_id,
        "alias": alias,
        "version_id": raw.version_id,
        "revision": raw.revision,
        "updated_at": raw.updated_at,
        "updated_by": raw.updated_by,
        "status": raw.status,
        "execution_mode": raw.execution_mode,
        "risk_level": raw.risk_level,
    }


def package_registry_view(
    connection: Connection,
    *,
    packages: Table,
    versions: Table,
    aliases: Table,
    package_id: str | None = None,
) -> list[dict[str, Any]]:
    """Packages with versions and alias pointers in 3 bulk queries.

    Replaces per-package follow-up queries when listing the registry (the
    shape the Harness workbench, P0-11, reads).
    """

    package_stmt = select(packages).order_by(packages.c.created_at, packages.c.package_id)
    if package_id is not None:
        package_stmt = package_stmt.where(packages.c.package_id == package_id)
    package_rows = [dict(row._mapping) for row in connection.execute(package_stmt)]
    if not package_rows:
        return []
    ids = [row["package_id"] for row in package_rows]

    version_stmt = (
        select(versions)
        .where(versions.c.package_id.in_(ids))
        .order_by(versions.c.created_at, versions.c.version_id)
    )
    versions_by_package: dict[str, list[dict[str, Any]]] = {pid: [] for pid in ids}
    for row in connection.execute(version_stmt):
        value = dict(row._mapping)
        value["primitive_ids"] = json.loads(value.pop("primitive_ids_json"))
        versions_by_package[value["package_id"]].append(value)

    alias_stmt = (
        select(aliases)
        .where(aliases.c.package_id.in_(ids))
        .order_by(aliases.c.package_id, aliases.c.alias)
    )
    aliases_by_package: dict[str, list[dict[str, Any]]] = {pid: [] for pid in ids}
    for row in connection.execute(alias_stmt):
        value = dict(row._mapping)
        aliases_by_package[value["package_id"]].append(value)

    return [
        {
            "package": row,
            "versions": versions_by_package.get(row["package_id"], []),
            "aliases": aliases_by_package.get(row["package_id"], []),
        }
        for row in package_rows
    ]


def version_snapshot_pin_view(
    connection: Connection,
    *,
    snapshots: Table,
    version_ids: Sequence[str],
) -> dict[str, dict[str, Any]]:
    """Latest snapshot identity per version in ONE query.

    Returns ``{version_id: {snapshot_id, content_hash, compiled_at}}`` -- the
    map an operation replay (P0-14) needs to re-verify a pinned snapshot
    without loading the payload bodies.
    """

    if not version_ids:
        return {}
    stmt = (
        select(
            snapshots.c.version_id,
            snapshots.c.snapshot_id,
            snapshots.c.content_hash,
            snapshots.c.compiled_at,
        )
        .where(snapshots.c.version_id.in_(list(version_ids)))
        .order_by(snapshots.c.version_id, snapshots.c.compiled_at, snapshots.c.snapshot_id)
    )
    latest: dict[str, dict[str, Any]] = {}
    for row in connection.execute(stmt):
        latest[row.version_id] = {
            "snapshot_id": row.snapshot_id,
            "content_hash": row.content_hash,
            "compiled_at": row.compiled_at,
        }
    return latest


__all__ = [
    "alias_resolution_view",
    "package_registry_view",
    "version_snapshot_pin_view",
]
