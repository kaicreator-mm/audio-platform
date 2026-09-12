"""Side-effect-free object-store composition shared by API and workers."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .base import ARTIFACTS, INGESTION, PRIMARY, TRAINING_POOL, BucketPolicy, ManagedObjectStore
from .boto3_client import create_boto3_client
from .bucket_map import BucketMappedObjectStore
from .filesystem import FilesystemObjectStore
from .s3 import S3Client, S3ObjectStore


def build_object_store(
    *,
    data_dir: Path,
    endpoint_url: str | None = None,
    region: str = "us-east-1",
    access_key_id: str | None = None,
    secret_access_key: str | None = None,
    ingestion_bucket: str = INGESTION.name,
    asset_bucket: str = "audio-assets",
    artifact_bucket: str = ARTIFACTS.name,
    training_bucket: str = TRAINING_POOL.name,
    addressing_style: str = "path",
    client_factory: Callable[..., S3Client] | None = None,
) -> ManagedObjectStore:
    """Build the application logical collections from explicit configuration.

    No network operation occurs while composing the adapter.  A missing S3
    endpoint selects the deterministic local backend; an endpoint requires
    both credentials and maps logical names to the operator-owned physical
    buckets.  The application never needs to know those physical names.
    """

    mapping = {
        INGESTION.name: ingestion_bucket,
        PRIMARY.name: asset_bucket,
        TRAINING_POOL.name: training_bucket,
        ARTIFACTS.name: artifact_bucket,
    }
    if endpoint_url is None:
        return BucketMappedObjectStore(
            FilesystemObjectStore(data_dir / "objects"),
            {name: name for name in mapping},
        )
    if not access_key_id or not secret_access_key:
        raise ValueError("S3 access_key_id and secret_access_key are required with an endpoint")
    make_client = client_factory or create_boto3_client
    client = make_client(
        endpoint_url=endpoint_url,
        region=region,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        addressing_style=addressing_style,
    )
    policies = {
        ingestion_bucket: BucketPolicy(
            ingestion_bucket,
            versioned=INGESTION.versioned,
            ttl_seconds=INGESTION.ttl_seconds,
            audit_deletions=INGESTION.audit_deletions,
        ),
        asset_bucket: BucketPolicy(
            asset_bucket,
            versioned=PRIMARY.versioned,
            ttl_seconds=PRIMARY.ttl_seconds,
            audit_deletions=PRIMARY.audit_deletions,
        ),
        artifact_bucket: BucketPolicy(
            artifact_bucket,
            versioned=ARTIFACTS.versioned,
            ttl_seconds=ARTIFACTS.ttl_seconds,
            audit_deletions=ARTIFACTS.audit_deletions,
        ),
        training_bucket: BucketPolicy(
            training_bucket,
            versioned=TRAINING_POOL.versioned,
            ttl_seconds=TRAINING_POOL.ttl_seconds,
            audit_deletions=TRAINING_POOL.audit_deletions,
        ),
    }
    return BucketMappedObjectStore(
        S3ObjectStore(client, policies=policies),
        mapping,
    )
