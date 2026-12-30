#!/usr/bin/env python3
"""Upload signed APK to private S3 storage with checksum metadata."""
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
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--context", required=True, type=Path)
    args = parser.parse_args()
    context = json.loads(args.context.read_text(encoding="utf-8"))
    data = args.apk.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    client = boto3.client(
        "s3", endpoint_url=os.environ["S3_ENDPOINT"], region_name=os.getenv("S3_REGION", "us-east-1"),
        aws_access_key_id=os.environ["S3_KEY"], aws_secret_access_key=os.environ["S3_SECRET"],
        config=Config(signature_version="s3v4", retries={"max_attempts": 2}),
    )
    key = f"mobile-apks/school-{int(context['school_id'])}/{context['app']}/{context['version']}/{int(context['version_code'])}.apk"
    client.put_object(
        Bucket=os.environ["S3_BUCKET_PRIVATE"], Key=key, Body=data,
        ContentType="application/vnd.android.package-archive", Metadata={"sha256": sha},
    )
    print(json.dumps({"apk_object_key": key, "sha256": sha, "size_bytes": len(data)}))


if __name__ == "__main__":
    main()
