"""Logical object-store collections and retention policy helpers."""

from __future__ import annotations

from collections.abc import Mapping

from .base import ARTIFACTS, INGESTION, PRIMARY, TRAINING_POOL, BucketPolicy

LOGICAL_POLICIES: Mapping[str, BucketPolicy] = {
    INGESTION.name: INGESTION,
    PRIMARY.name: PRIMARY,
    ARTIFACTS.name: ARTIFACTS,
    TRAINING_POOL.name: TRAINING_POOL,
}


def policy_for(bucket: str) -> BucketPolicy:
    """Resolve a logical bucket policy without allowing unknown collections."""

    try:
        return LOGICAL_POLICIES[bucket]
    except KeyError as exc:
        raise ValueError(f"unknown logical bucket {bucket!r}") from exc


def policy_map() -> dict[str, BucketPolicy]:
    """Return a copy suitable for configuring a concrete adapter."""

    return dict(LOGICAL_POLICIES)


__all__ = ["LOGICAL_POLICIES", "policy_for", "policy_map"]
