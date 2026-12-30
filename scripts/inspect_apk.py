#!/usr/bin/env python3
"""Verify APK signature and report its SHA-256 without writing secrets to logs."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--apksigner", required=True)
    args = parser.parse_args()
    if not args.apk.is_file():
        raise SystemExit("Release APK is missing")
    result = subprocess.run(
        [args.apksigner, "verify", "--verbose", "--print-certs", str(args.apk)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise SystemExit("apksigner verification failed")
    match = re.search(r"Signer #1 certificate SHA-256 digest:\s*([0-9a-fA-F:]+)", result.stdout + result.stderr)
    if not match:
        raise SystemExit("Could not read APK signing certificate fingerprint")
    digest = hashlib.sha256(args.apk.read_bytes()).hexdigest()
    print(json.dumps({
        "sha256": digest,
        "size_bytes": args.apk.stat().st_size,
        "certificate_fingerprint": match.group(1).upper(),
    }))


if __name__ == "__main__":
    main()
