"""Transport-neutral read models for the operator console.

These builders replace N+1 graph reads (per-version follow-up queries) with a
bounded number of bulk/JOIN queries.  Read models may denormalize for display
but never decide domain policy; application code remains the policy owner.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Table, select
from sqlalchemy.engine import Connection


def _decode_version_from(
    version_row: Mapping[str, Any], asset_links: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    from ..repository import _decode_version

    return _decode_version(version_row, asset_links)


def _decode_asset_from(asset_row: Mapping[str, Any]) -> dict[str, Any]:
    from ..repository import _decode_asset

    return _decode_asset(asset_row)


def version_rows_with_assets(
    connection: Connection,
    *,
    versions: Table,
    version_lifecycle: Table,
    version_assets: Table,
    assets: Table,
    song_id: str | None = None,
    version_ids: Sequence[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Return version rows (with asset_links and lifecycle state) in 3 queries.

    Bulk reads a whole song's version graph (or an explicit version-id set)
    instead of issuing one follow-up query tree per version.
    """

    from ..repository import _row

    version_stmt = select(versions)
    if song_id is not None:
        version_stmt = version_stmt.where(versions.c.work_id == song_id)
    if version_ids is not None:
        version_stmt = version_stmt.where(versions.c.id.in_(list(version_ids)))
    version_rows = {_row(entry)["id"]: _row(entry) for entry in connection.execute(version_stmt)}
    ids = list(version_rows)
    if not ids:
        return {}

    lifecycle_stmt = select(version_lifecycle).where(version_lifecycle.c.version_id.in_(ids))
    lifecycle_by_version = {
        _row(entry)["version_id"]: _row(entry)["state"]
        for entry in connection.execute(lifecycle_stmt)
    }

    link_stmt = (
        select(version_assets.c.version_id, version_assets.c.role, assets)
        .join(assets, version_assets.c.asset_id == assets.c.id)
        .where(version_assets.c.version_id.in_(ids))
        .order_by(version_assets.c.version_id, version_assets.c.role)
    )
    links_by_version: dict[str, list[dict[str, Any]]] = {version_id: [] for version_id in ids}
    for entry in connection.execute(link_stmt):
        raw = _row(entry)
        version_id = raw.pop("version_id")
        role = raw.pop("role")
        links_by_version[version_id].append({"role": role, "asset": _decode_asset_from(raw)})

    result: dict[str, dict[str, Any]] = {}
    for version_id, version_row in version_rows.items():
        value = _decode_version_from(version_row, links_by_version.get(version_id, []))
        value["state"] = lifecycle_by_version.get(version_id, "draft")
        result[version_id] = value
    return result


def version_nodes(
    connection: Connection,
    *,
    versions: Table,
    version_lifecycle: Table,
    version_assets: Table,
    assets: Table,
    operations: Table,
    operation_inputs: Table,
    song_id: str,
) -> tuple[dict[str, Any], ...]:
    """Song version graph as a tuple of ``{"version": ..., "input_operation_id": ...}``.

    Uses two bulk queries: the versions-with-assets read model plus a single
    JOIN that maps every output version to its producing operation.
    """

    rows = version_rows_with_assets(
        connection,
        versions=versions,
        version_lifecycle=version_lifecycle,
        version_assets=version_assets,
        assets=assets,
        song_id=song_id,
    )
    if not rows:
        return ()

    from ..repository import _row

    producer_stmt = (
        select(operations.c.output_version_id, operations.c.id)
        .where(operations.c.output_version_id.in_(list(rows)))
        .order_by(operations.c.created_at, operations.c.id)
    )
    producer_by_version: dict[str, str | None] = {version_id: None for version_id in rows}
    for entry in connection.execute(producer_stmt):
        producer_by_version.setdefault(_row(entry)["output_version_id"], _row(entry)["id"])

    ordered = sorted(
        rows.values(),
        key=lambda value: (str(value.get("created_at", "")), str(value.get("id", ""))),
    )
    return tuple(
        {
            "version": value,
            "input_operation_id": producer_by_version.get(str(value.get("id"))),
        }
        for value in ordered
    )


__all__ = ["version_nodes", "version_rows_with_assets"]
