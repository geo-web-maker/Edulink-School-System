# EduLink Phase 2 execution report

**Execution date:** 2026-12-20  
**Historical note:** This report records the Phase 2 handoff at its original timestamp. The deferred M01–M15 module source work was completed in a later 21 December pass; see `COMPLETION_REPORT.md`, `STATE.md`, and `OWNER_VERIFY_FINAL.md` for the current consolidated state.
**Phase status:** Source implementation advanced; release, infrastructure and real-device acceptance remain open.  
**Owner decision:** The owner explicitly authorized moving to Phase 2 while Phase 0/1 tests remain pending and said they will run the tests. This authorization is recorded as a phase-order exception, not as a passed test gate.

## Work implemented

### Parent Android shell

- Added a Capacitor configuration for the Parent app with school-specific Android application ID, HTTPS scheme and cleartext traffic disabled.
- Added Android manifest/network-security/FileProvider overrides and native plugins for immutable school configuration, web-bundle lifecycle and native APK installation.
- The authoritative school/app identity and API endpoint are fetched from a server-side build context and embedded as `native-config.json` in the signed APK. The native plugin persists that value separately from OTA assets so a web bundle cannot switch the school identity.
- Native builds set `VITE_NATIVE_APP=true`; the Vite config omits the PWA plugin during native packaging, so the APK does not generate/register a service worker.
- Parent bearer tokens use the Capacitor secure-storage plugin. Browser/PWA tokens remain browser-local; the native code migrates an existing legacy token once and removes the browser copy.
- Added Android Back-button behavior and online/offline/server-unreachable status handling.

### Verified-host tenant routing and domains

- Added verified Host-based API tenant resolution, with `X-Forwarded-Host` accepted only from an exact trusted proxy IP.
- A resolved API host is authoritative; a `school_id` in a request body cannot change tenant scope.
- Added owner-hosted exceptions for superadmin, build callback and app-bundle control-plane routes. The mobile callbacks require `MOBILE_BUILD_TOKEN`; publication requires `RELEASE_PUBLISH_KEY`; public bundle lookup is rate-limited and returns short-lived signed URLs.
- Added Admin domain onboarding with TXT proof, four CNAME records and DNS verification, plus EduLink-managed fallback hostnames.
- Edge TLS certificate provisioning remains a hosting-provider/owner operation and was not performed here.

### Per-school signing-key vault

- Added a unique RSA-2048 JKS per school, with randomized alias/passwords and long validity.
- JKS bytes and signing secrets are encrypted with AES-GCM using a 32-byte environment master key; encrypted key material is stored in private S3-compatible storage.
- Added Superadmin create-key, encrypted backup and restore flows.
- Backup and restore validate the school-bound encryption, key alias, archive membership/size and actual certificate fingerprint read from the decrypted JKS using `keytool`; restore rejects a fingerprint mismatch.
- Added `RESTORE_KEYS.md` with backup, restore, master-key recovery and rotation warnings.

### Build and live-update delivery

- Added a single GitHub `workflow_dispatch` Android workflow with `school_slug`, `app`, `version` and build-record ID inputs; only the Parent native shell is selectable.
- Added backend build preflight for key decryptability, private-storage write/delete, repository access and workflow availability.
- Added per-school build records and server-side school authorization; school admins can see/request only their school's builds, while Superadmin has a global build overview.
- Added Admin Mobile apps page with status, version code, APK size, signing fingerprint, SHA-256, short-lived download link and QR code.
- Android workflow builds debug and signed release APK artifacts, verifies `apksigner`, calculates checksum/size/fingerprint, uploads privately and reports completion to the API.
- Added per-role school-neutral web-bundle release workflow, API version reservation, private object upload, checksum validation, signed URL delivery and native compatibility floor.
- Parent native client checks updates every 30 minutes and on resume, verifies SHA-256, stages the update, applies after a five-minute background interval, and confirms only after a non-empty route renders and an authenticated API call succeeds. Unconfirmed updates roll back on the next native launch and the failed version is marked bad.
- Added HTTP 426 minimum-client-build behavior with `Cache-Control: no-store` and same-school signed APK URL/checksum when an eligible build is available.
- Added a fail-closed release gate to both delivery workflows and included Phase 2 tests in regular CI.

## Checks completed in this environment

| Check | Result |
|---|---|
| `npm run test:ui` | PASS — 11/11 shared workspace tests |
| `npm run test:phase2` | PASS — 8/8 Android/native source tests |
| `python -m pytest -q scripts/tests` | PASS — 2/2 native configuration tests |
| `python -m compileall -q backend scripts` | PASS |
| `node --check` for all `.mjs` scripts | PASS |
| PyYAML parse of CI, Android build and web-bundle workflows | PASS |
| JKS certificate fingerprint command shape | Manually checked with a temporary local test JKS; no school key generated or retained |

## Not run / owner actions required

- `python -m pytest -q backend/tests scripts/tests` — NOT RUN to completion: collection stops because `sqlmodel` is not installed (`ModuleNotFoundError`).
- Alembic upgrade/downgrade including `0004_phase2_delivery` on fresh SQLite/Postgres — NOT RUN; backend dependency environment is incomplete and no Postgres service is available.
- Ruff, app lint, four Vite production builds and Playwright — NOT RUN; workspace dependencies are not installed and there is no root `package-lock.json`. Network/cache access previously prevented npm install/lockfile creation.
- Android debug/release APK build, `apksigner`, Gradle, `sdkmanager`, `adb` and physical-device tests — NOT RUN; Android SDK/Gradle/adb tools and devices are not present in this execution environment.
- Remote GitHub workflow execution — NOT RUN; the repository is not connected to the owner's GitHub runner/secrets.
- S3 storage, live domain DNS, edge TLS, key backup/restore against real storage, two-school certificate separation, Admin download/QR and 426 upgrade — NOT RUN; no production credentials/services are connected.
- OTA apply/rollback for a good bundle, crashing bundle and blank-screen bundle — NOT RUN; requires a built Parent APK, object storage, deployed API and dedicated Android test device.
- Teacher/Admin/Superadmin Capacitor shells — NOT STARTED. This phase deliberately enables Parent first; the other apps continue as web/PWA apps until Parent native acceptance is complete.
- Phase 3/deferred mockup modules — NOT STARTED.

## Key limitations and risks carried forward

1. No APK or release artifact was generated in this environment. The workflows and source code must pass the owner's configured GitHub build before distribution.
2. The root npm lockfile remains absent. Generate and commit `package-lock.json` in a network-enabled environment before production use.
3. Do not raise `MINIMUM_CLIENT_BUILD` until every affected school has a compatible, signed APK available and an owner-tested upgrade path.
4. Do not change `KEY_ENCRYPTION_MASTER_KEY` without a planned re-encryption migration and verified offline backups. A key rotation can make all existing school signing keys unusable.
5. The native Parent app is the only Capacitor app enabled. Teacher offline write/sync acceptance remains outstanding and must be completed before enabling a Teacher native shell.
6. Phase 0 and Phase 1 exit gates remain pending owner verification. Phase 2 is not marked passed until the complete owner checklist has evidence.

See `OWNER_VERIFY.md`, `STATE.md`, `BLOCKED.md`, `docs/ANDROID_RELEASE.md` and `RESTORE_KEYS.md` for the owner runbook.
