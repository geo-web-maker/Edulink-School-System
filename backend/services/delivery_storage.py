"""Small S3-compatible storage adapter for private release artifacts."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from .. import config


class StorageNotConfigured(RuntimeError):
    pass


def storage_ready() -> bool:
    return bool(config.S3_ENDPOINT and config.S3_BUCKET_PRIVATE and config.S3_KEY and config.S3_SECRET)


@lru_cache(maxsize=1)
def _client() -> Any:
    if not storage_ready():
        raise StorageNotConfigured("Private object storage is not configured")
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=config.S3_ENDPOINT,
        region_name=config.S3_REGION or "us-east-1",
        aws_access_key_id=config.S3_KEY,
        aws_secret_access_key=config.S3_SECRET,
        config=Config(
            signature_version="s3v4",
            retries={"max_attempts": 2},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def upload_private(key: str, data: bytes, content_type: str) -> None:
    _client().put_object(Bucket=config.S3_BUCKET_PRIVATE, Key=key, Body=data, ContentType=content_type)


def download_private(key: str) -> bytes:
    response = _client().get_object(Bucket=config.S3_BUCKET_PRIVATE, Key=key)
    return response["Body"].read()


def delete_private(key: str) -> None:
    _client().delete_object(Bucket=config.S3_BUCKET_PRIVATE, Key=key)


def presigned_download(key: str, expires_seconds: int = 300, filename: str | None = None) -> str:
    params: dict[str, Any] = {"Bucket": config.S3_BUCKET_PRIVATE, "Key": key}
    if filename:
        safe = filename.replace('"', "_").replace("\\", "_").replace("/", "_")
        params["ResponseContentDisposition"] = f'attachment; filename="{safe}"'
    return _client().generate_presigned_url(
        "get_object", Params=params, ExpiresIn=max(30, min(int(expires_seconds), 900))
    )


def object_metadata(key: str) -> dict[str, Any] | None:
    try:
        return _client().head_object(Bucket=config.S3_BUCKET_PRIVATE, Key=key)
    except Exception:
        return None


def object_exists(key: str) -> bool:
    return object_metadata(key) is not None


def preflight_storage_write() -> None:
    """Prove CI artifact storage is writable without leaving a test object."""
    import secrets
    key = f"preflight/mobile-build-{secrets.token_hex(16)}.tmp"
    upload_private(key, b"edulink-storage-preflight", "text/plain")
    delete_private(key)
