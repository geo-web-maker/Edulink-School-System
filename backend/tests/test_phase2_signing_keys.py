"""Focused tests for the per-school AES-GCM signing-key envelope."""
import base64

import pytest

from backend import config
from backend.services.signing_keys import (
    _encrypt_file, decrypt_keystore_bytes, decrypt_secret_bundle, encrypt_secret_bundle,
)


def test_signing_key_and_password_envelopes_round_trip_per_school(monkeypatch):
    master_key = b"\x21" * 32
    monkeypatch.setattr(config, "KEY_ENCRYPTION_MASTER_KEY", base64.urlsafe_b64encode(master_key).decode())
    school_id = 29
    raw_keystore = b"test-jks-bytes-that-are-never-written-to-a-repo"
    encrypted_keystore = _encrypt_file(raw_keystore, school_id)
    secrets = {"alias": "edulink-29-random", "store_password": "random-store", "key_password": "random-key"}
    encrypted_secrets = encrypt_secret_bundle(school_id, secrets)

    assert encrypted_keystore != raw_keystore
    assert decrypt_keystore_bytes(school_id, encrypted_keystore) == raw_keystore
    assert decrypt_secret_bundle(school_id, encrypted_secrets) == secrets


def test_signing_key_envelopes_cannot_be_replayed_across_schools(monkeypatch):
    master_key = b"\x22" * 32
    monkeypatch.setattr(config, "KEY_ENCRYPTION_MASTER_KEY", base64.urlsafe_b64encode(master_key).decode())
    encrypted_keystore = _encrypt_file(b"school 1 key", 1)
    encrypted_secrets = encrypt_secret_bundle(1, {"alias": "school-1"})

    with pytest.raises(Exception):
        decrypt_keystore_bytes(2, encrypted_keystore)
    with pytest.raises(Exception):
        decrypt_secret_bundle(2, encrypted_secrets)
