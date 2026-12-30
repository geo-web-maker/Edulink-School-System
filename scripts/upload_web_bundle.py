#!/usr/bin/env python3
"""Upload a global per-role web bundle to private storage with a checksum."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path

import boto3
from botocore.config import Config


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip", required=True, type=Path)
    parser.add_argument("--app", required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    data = args.zip.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    client = boto3.client(
        "s3", endpoint_url=os.environ["S3_ENDPOINT"], region_name=os.getenv("S3_REGION", "us-east-1"),
        aws_access_key_id=os.environ["S3_KEY"], aws_secret_access_key=os.environ["S3_SECRET"],
        config=Config(signature_version="s3v4", retries={"max_attempts": 2}),
    )
    key = f"web-bundles/{args.app}/{args.version}/bundle.zip"
    client.put_object(
        Bucket=os.environ["S3_BUCKET_PRIVATE"], Key=key, Body=data,
        ContentType="application/zip", Metadata={"sha256": sha},
    )
    print(json.dumps({"bundle_object_key": key, "sha256": sha, "size_bytes": len(data)}))


if __name__ == "__main__":
    main()
