#!/usr/bin/env python3
"""Decrypt an encrypted school keystore only inside the ephemeral CI runner."""
from __future__ import annotations

import argparse
import base64
import json
import os
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def master_key() -> bytes:
    raw = os.environ.get("KEY_ENCRYPTION_MASTER_KEY", "").strip()
    if not raw:
        raise RuntimeError("KEY_ENCRYPTION_MASTER_KEY is missing")
    if len(raw) == 64 and all(ch in "0123456789abcdefABCDEF" for ch in raw):
        value = bytes.fromhex(raw)
    else:
        value = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    if len(value) != 32:
        raise RuntimeError("KEY_ENCRYPTION_MASTER_KEY must decode to 32 bytes")
    return value


def decrypt_blob(data: bytes, aad: bytes, key: bytes) -> bytes:
    if len(data) < 29 or not data.startswith(b"ELKS1"):
        raise RuntimeError("Encrypted keystore format is invalid")
    return AESGCM(key).decrypt(data[5:17], data[17:], aad)


def decrypt_secrets(value: str, school_id: int, key: bytes) -> dict[str, str]:
    packed = base64.urlsafe_b64decode(value.encode("ascii"))
    clear = AESGCM(key).decrypt(
        packed[:12], packed[12:], f"edulink-school-signing-key:{school_id}:v1".encode()
    )
    result = json.loads(clear)
    if not isinstance(result, dict) or not all(isinstance(v, str) for v in result.values()):
        raise RuntimeError("Encrypted signing metadata is invalid")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    context = json.loads(args.context.read_text(encoding="utf-8"))
    school_id = int(context["school_id"])
    key = master_key()
    request = urllib.request.Request(str(context["keystore_download_url"]), headers={"User-Agent": "EduLink-build-runner"})
    with urllib.request.urlopen(request, timeout=60) as response:
        encrypted = response.read(5 * 1024 * 1024 + 1)
    if len(encrypted) > 5 * 1024 * 1024:
        raise RuntimeError("Encrypted key file exceeds expected size")
    keystore = decrypt_blob(encrypted, f"edulink-school-keystore:{school_id}:v1".encode(), key)
    secrets = decrypt_secrets(context["encrypted_secrets"], school_id, key)
    if secrets.get("alias") != context.get("key_alias"):
        raise RuntimeError("Key alias does not match the build context")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    keystore_path = args.output_dir / "school-release.jks"
    properties_path = args.output_dir / "signing.properties"
    keystore_path.write_bytes(keystore)
    keystore_path.chmod(0o600)
    # Java Properties escapes backslash and colon. Passwords are URL-safe random values.
    lines = [
        f"storePassword={secrets['store_password']}",
        f"keyAlias={secrets['alias']}",
        f"keyPassword={secrets['key_password']}",
    ]
    properties_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    properties_path.chmod(0o600)
    print(json.dumps({"keystore_path": str(keystore_path), "properties_path": str(properties_path)}))


if __name__ == "__main__":
    main()
