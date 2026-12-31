# EduLink school signing-key backup and restore

## Purpose

Each school has one Android JKS signing key, shared by that school's native role apps. The JKS bytes are AES-GCM encrypted before upload to the private S3-compatible bucket. The database stores only the object key, alias, certificate fingerprint, and an AES-GCM encrypted password bundle. Neither password nor plaintext JKS is returned by the API.

The same key must be used for every in-place update of a given school package ID. Losing the key means Android will not allow a future APK with a different certificate to replace that installed package.

## Before using the backup controls

1. Set `KEY_ENCRYPTION_MASTER_KEY` to a cryptographically random 32-byte value, encoded as 64 hex characters or URL-safe base64. Keep an offline recovery copy in an approved secrets vault.
2. Configure the private S3-compatible bucket (`S3_ENDPOINT`, `S3_REGION`, `S3_BUCKET_PRIVATE`, `S3_KEY`, `S3_SECRET`). Do not enable public bucket access.
3. Install `keytool` on the API host. School enrollment attempts to create the key automatically; if infrastructure was not ready at enrollment, a superadmin can use **Create key** in the Schools page.
4. Confirm the school's key status is **Ready** and record its certificate fingerprint in the school's controlled deployment record.

To create a master key once, run this locally in a trusted secrets-management environment (do not put the generated value in source control or a ticket):

```bash
python -c 'import secrets; print(secrets.token_hex(32))'
```

## Export an encrypted backup

1. Sign in to the Superadmin app.
2. Open **Schools** and locate the school.
3. Select **Encrypted backup** in the Signing key column.
4. Store the downloaded `edulink-school-<id>-signing-key.jks.enc.zip` in an access-controlled offline backup location, separate from the API database and object bucket.
5. Do not email the archive or attach it to ordinary support tickets. It contains encrypted material, but its recovery depends on the master key.

The API validates that the archive can be decrypted before export. The archive contains exactly `manifest.json` and `keystore.jks.aesgcm`; it does not contain a plaintext JKS.

## Restore

1. Restore the **same** `KEY_ENCRYPTION_MASTER_KEY` used when the backup was created. A different master key cannot decrypt the archive.
2. Confirm the target school record exists and double-check its school ID. The API binds authenticated data to that numeric school ID and rejects a backup created for another school.
3. In Superadmin > Schools, use **Restore backup** for the intended school and select the ZIP archive.
4. The API checks the archive's exact member list and size limits, format version, school ID, encrypted password bundle, encrypted JKS, alias agreement, and the actual certificate fingerprint read from the decrypted JKS with `keytool` before uploading the restored encrypted object and updating the database row. The API host therefore needs `keytool` available for both backup verification and restore.
5. Confirm the school's certificate fingerprint matches the fingerprint recorded before the restore.
6. Request a new parent APK build and compare its `apksigner` certificate fingerprint with the restored key's fingerprint. Do not distribute the APK unless they match.

Equivalent API operations for controlled recovery scripts are:

- `GET /api/superadmin/schools/{school_id}/signing-key/backup`
- `POST /api/superadmin/schools/{school_id}/signing-key/restore` using multipart field `backup`

Both require a Superadmin bearer token. The restore API accepts archives up to 5 MiB. It replaces the old encrypted object only after the uploaded replacement has been validated and stored.

## Master-key rotation warning

Changing `KEY_ENCRYPTION_MASTER_KEY` without re-encrypting every school's encrypted JKS and password bundle will make those signing keys unusable. There is no unattended rotation workflow in this phase. Treat a master-key rotation as a planned maintenance operation: pause new builds; inventory all school keys; verify off-site backups; implement and test a migration that decrypts with the old key and re-encrypts with the new key; verify every certificate fingerprint is unchanged; then update the service secret. Do not rotate by simply replacing the environment variable.

## Restore drill evidence

Record the school ID, backup date, operator, old/new certificate fingerprint, restore date, and result in the owner acceptance sheet. The restore flow is implemented but was **not exercised against real object storage in this execution environment**. Mark the drill NOT RUN until a controlled backup has actually been restored and used to sign an APK.
