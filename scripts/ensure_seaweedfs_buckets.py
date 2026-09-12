"""Create configured S3 buckets on the already-running SeaweedFS gateway.

This is an idempotent operator command. It never starts/stops Compose and it
reads credentials only from process environment variables. The default is the
internal app's asset bucket; pass ``--all-configured`` to ensure every logical
bucket is present.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Iterable

from adapters.storage.boto3_client import create_boto3_client
from adapters.storage.buckets import ensure_bucket

_BUCKET_ENV = (
    "AUDIO_PLATFORM_S3_INGESTION_BUCKET",
    "AUDIO_PLATFORM_S3_ASSET_BUCKET",
    "AUDIO_PLATFORM_S3_ARTIFACT_BUCKET",
    "AUDIO_PLATFORM_S3_TRAINING_BUCKET",
)


def _configured_buckets(*, all_configured: bool, selected: Iterable[str]) -> list[str]:
    values = list(selected)
    if all_configured:
        values.extend(os.environ.get(name, "") for name in _BUCKET_ENV)
    if not values:
        values.append(os.environ.get("AUDIO_PLATFORM_S3_ASSET_BUCKET", "audio-assets"))
    normalized = [value.strip() for value in values if value and value.strip()]
    return list(dict.fromkeys(normalized))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default=os.environ.get("AUDIO_PLATFORM_S3_ENDPOINT_URL"))
    parser.add_argument("--region", default=os.environ.get("AUDIO_PLATFORM_S3_REGION", "us-east-1"))
    parser.add_argument("--bucket", action="append", default=[])
    parser.add_argument("--all-configured", action="store_true")
    args = parser.parse_args()
    endpoint = args.endpoint
    access_key = os.environ.get("AUDIO_PLATFORM_S3_ACCESS_KEY_ID")
    secret_key = os.environ.get("AUDIO_PLATFORM_S3_SECRET_ACCESS_KEY")
    if not all(isinstance(value, str) and value for value in (endpoint, access_key, secret_key)):
        parser.error("endpoint and AUDIO_PLATFORM_S3_ACCESS_KEY_ID/SECRET_ACCESS_KEY are required")
    assert isinstance(endpoint, str)
    assert isinstance(access_key, str)
    assert isinstance(secret_key, str)
    client = create_boto3_client(
        endpoint_url=endpoint,
        region=args.region,
        access_key_id=access_key,
        secret_access_key=secret_key,
    )
    for bucket in _configured_buckets(all_configured=args.all_configured, selected=args.bucket):
        print(f"{bucket}: {ensure_bucket(client, bucket)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
