"""Small composition helper for the optional boto3 S3 client.

The storage contract deliberately exposes the provider-neutral ``S3Client``
protocol instead of leaking boto3 into the application layer. This module is
the only place where the concrete SDK is constructed. Importing the module is
side-effect free; a network connection is created only when the returned
client is used by ``S3ObjectStore``.
"""

from __future__ import annotations

from typing import Any, cast

from .s3 import S3Client


def create_boto3_client(
    *,
    endpoint_url: str,
    region: str,
    access_key_id: str,
    secret_access_key: str,
    addressing_style: str = "path",
) -> S3Client:
    """Construct a synchronous boto3 S3 client for an S3-compatible service.

    Credentials are accepted only as arguments from the process environment;
    this function never logs or serializes them. ``addressing_style=path`` is
    required for the deployed SeaweedFS gateway and avoids DNS bucket names on
    an intranet endpoint.
    """

    if not endpoint_url or not region or not access_key_id or not secret_access_key:
        raise ValueError("S3 endpoint, region, access key, and secret key are required")
    if addressing_style != "path":
        raise ValueError("only path-style S3 addressing is supported")
    try:
        import boto3
        from botocore.config import Config
    except ImportError as exc:  # pragma: no cover - dependency is pinned in the workspace
        raise RuntimeError("boto3 is required for the configured S3 object store") from exc
    config: Any = Config(
        signature_version="s3v4",
        s3={"addressing_style": addressing_style},
        retries={"max_attempts": 2, "mode": "standard"},
    )
    return cast(
        S3Client,
        boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            config=config,
        ),
    )
