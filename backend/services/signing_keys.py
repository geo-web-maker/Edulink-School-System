"""Per-school Android signing keys, encrypted at rest before private object storage."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import config
from ..models import SchoolSigningKey
from .delivery_storage import StorageNotConfigured, upload_private


class SigningKeyError(RuntimeError):
    pass


def _master_key() -> bytes:
    raw = config.KEY_ENCRYPTION_MASTER_KEY.strip()
    if not raw:
        raise SigningKeyError("KEY_ENCRYPTION_MASTER_KEY is not configured")
    try:
        decoded = bytes.fromhex(raw) if re.fullmatch(r"[0-9a-fA-F]{64}", raw) else base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    except Exception as exc:
        raise SigningKeyError("KEY_ENCRYPTION_MASTER_KEY must be base64 or 64-character hex") from exc
    if len(decoded) != 32:
        raise SigningKeyError("KEY_ENCRYPTION_MASTER_KEY must decode to exactly 32 bytes")
    return decoded


def encrypt_secret_bundle(school_id: int, values: dict[str, str], master_key: bytes | None = None) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key = master_key or _master_key()
    nonce = secrets.token_bytes(12)
    aad = f"edulink-school-signing-key:{school_id}:v1".encode()
    clear = json.dumps(values, separators=(",", ":")).encode()
    cipher = AESGCM(key).encrypt(nonce, clear, aad)
    return base64.urlsafe_b64encode(nonce + cipher).decode()


def decrypt_secret_bundle(school_id: int, payload: str, master_key: bytes | None = None) -> dict[str, str]:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    key = master_key or _master_key()
    packed = base64.urlsafe_b64decode(payload.encode())
    nonce, cipher = packed[:12], packed[12:]
    aad = f"edulink-school-signing-key:{school_id}:v1".encode()
    clear = AESGCM(key).decrypt(nonce, cipher, aad)
    value = json.loads(clear)
    if not isinstance(value, dict) or not all(isinstance(item, str) for item in value.values()):
        raise SigningKeyError("Encrypted signing metadata is invalid")
    return value



def inspect_keystore_fingerprint(keystore_bytes: bytes, alias: str, store_password: str) -> str:
    """Read the certificate fingerprint from JKS bytes without persisting plaintext beyond a temp dir."""
    keytool = shutil.which("keytool")
    if not keytool:
        raise SigningKeyError("keytool is unavailable for signing-key verification")
    if not alias or not store_password:
        raise SigningKeyError("Signing-key alias or password is missing")
    with tempfile.TemporaryDirectory(prefix="edulink-key-inspect-") as temp_dir:
        path = Path(temp_dir) / "school-release.jks"
        path.write_bytes(keystore_bytes)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        listed = subprocess.run(
            [keytool, "-list", "-v", "-keystore", str(path), "-storepass", store_password, "-alias", alias],
            capture_output=True, text=True, timeout=30, check=False,
        )
        match = re.search(r"SHA256:\s*([0-9A-F:]{32,})", listed.stdout + listed.stderr, re.I)
        if listed.returncode != 0 or not match:
            raise SigningKeyError("Could not verify the signing-key certificate fingerprint")
        return match.group(1).upper()

def generate_and_store_school_key(school_id: int, db) -> SchoolSigningKey:
    """Generate JKS with keytool, encrypt file and credentials, then persist only metadata."""
    keytool = shutil.which("keytool")
    if not keytool:
        raise SigningKeyError("keytool is unavailable on this server")
    _master_key()  # fail before creating any plaintext key material
    if not config.S3_BUCKET_PRIVATE:
        raise StorageNotConfigured("Private S3 bucket is not configured")

    alias = f"edulink-{school_id}-{secrets.token_hex(6)}"
    store_password = secrets.token_urlsafe(32)
    key_password = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(prefix="edulink-signing-") as temp_dir:
        path = Path(temp_dir) / "school-release.jks"
        dname = f"CN=EduLink School {school_id}, OU=Mobile Apps, O=EduLink, C=UG"
        command = [
            keytool, "-genkeypair", "-v", "-keystore", str(path), "-storetype", "JKS",
            "-storepass", store_password, "-keypass", key_password, "-alias", alias,
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "9125", "-dname", dname, "-noprompt",
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=90, check=False)
        if result.returncode != 0 or not path.is_file():
            raise SigningKeyError("keytool failed to generate a school signing key")
        fingerprint = inspect_keystore_fingerprint(path.read_bytes(), alias, store_password)
        encrypted_file = _encrypt_file(path.read_bytes(), school_id)
        object_key = f"signing-keys/school-{school_id}/{secrets.token_hex(16)}.jks.aesgcm"
        upload_private(object_key, encrypted_file, "application/octet-stream")

    row = SchoolSigningKey(
        school_id=school_id,
        object_key=object_key,
        key_alias=alias,
        encrypted_secrets=encrypt_secret_bundle(
            school_id,
            {"alias": alias, "store_password": store_password, "key_password": key_password},
        ),
        certificate_fingerprint=fingerprint,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _encrypt_file(data: bytes, school_id: int) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = secrets.token_bytes(12)
    aad = f"edulink-school-keystore:{school_id}:v1".encode()
    return b"ELKS1" + nonce + AESGCM(_master_key()).encrypt(nonce, data, aad)


def decrypt_keystore_bytes(school_id: int, encrypted: bytes, master_key: bytes | None = None) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not encrypted.startswith(b"ELKS1") or len(encrypted) < 34:
        raise SigningKeyError("Encrypted keystore backup has an invalid header")
    nonce, ciphertext = encrypted[5:17], encrypted[17:]
    aad = f"edulink-school-keystore:{school_id}:v1".encode()
    return AESGCM(master_key or _master_key()).decrypt(nonce, ciphertext, aad)


def safe_keystore_filename(school_id: int) -> str:
    return f"edulink-school-{int(school_id)}-signing-key.jks.enc"


def fingerprint_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
