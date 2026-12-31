# OWNER_VERIFY

**Owner-requested phase advancement:** The owner asked that work proceed to
Phase 1 and said they will run the tests. Phase 0 therefore remains
`PENDING OWNER TESTS`; advancing the source work is not evidence that Phase 0
passed. Phase 1 source work is also `PENDING OWNER VERIFICATION` until the
commands and manual checks below have been completed.

Run commands from the EduLink repository root (the directory containing
`backend/`, `apps/`, `packages/` and `tools/`). Use disposable databases for
migration tests.

## Phase 0 — complete these verification steps first

| # | Step | Command or action | Expected result |
|---|---|---|---|
| 1 | Install backend dependencies | `python3 -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements.txt -r backend/requirements-dev.txt` | All backend runtime and test dependencies install successfully. |
| 2 | Fresh SQLite migrations | `rm -f /tmp/edulink_migration_check.db && ENVIRONMENT=production SECRET_KEY=replace-with-a-random-secret DATABASE_URL=sqlite:////tmp/edulink_migration_check.db python -m alembic -c backend/alembic.ini upgrade head` | Exits 0; initial schema, staff flags and impersonation grant tables/indexes exist. |
| 3 | Postgres migrations | Use the same Alembic command with a disposable `postgresql+psycopg2://...` `DATABASE_URL`. | Exits 0; all tables/indexes exist. Confirm the migration on the actual target Postgres version. |
| 4 | Pytest | `. .venv/bin/activate && python -m pytest -q backend/tests` | All tests pass, including P0 ownership, token misuse, tenant isolation, grading, password flows and the new audience/impersonation tests. |
| 5 | Backend smoke | Start `ENVIRONMENT=development SECRET_KEY=local-check DATABASE_URL=sqlite:////tmp/edulink_smoke_owner.db uvicorn backend.main:app --port 8765`; then run `BASE_URL=http://localhost:8765 SMOKE_DB=/tmp/edulink_smoke_owner.db python tools/smoke_e2e.py`. | Core smoke suite passes; first-login check is PASS rather than SKIP. |
| 6 | Parent ownership regressions | Include tests for a parent requesting another parent's JSON results, report-card PDF and fees. | All cross-parent attempts are denied; same-parent/same-school requests still succeed. |
| 7 | Parent/staff password flows | Complete temporary-password first login and forgot-password OTP reset with development SMS output. | Both flows work; unknown phone responses remain indistinguishable from known phone responses. |
| 8 | Real SMS provider | Configure EgoSMS credentials in a protected environment and run parent OTP, staff 2FA and password-reset requests. | Messages reach intended phones and OTPs verify. Development SMS logs do not satisfy this check. |

## Phase 1 — four apps and shared workspace

### Install and static/browser checks

```bash
npm install
# Once registry access is available, commit the generated package-lock.json.
npm run lint:apps
npm run test:ui   # latest source run: 20/20 passed
npm run build
npx playwright install chromium
npm run test:e2e
```

The four workspaces build independently with:

```bash
npm run build:parent
npm run build:teacher
npm run build:admin
npm run build:superadmin
```

Expected dev ports are parent `5173`, teacher `5174`, admin `5175`, and
superadmin `5176`. Configure each app from its `.env.example`; ensure backend
`ALLOWED_ORIGINS` includes the exact local or deployed origins. In
`apps/superadmin/.env`, set `VITE_ADMIN_APP_URL` to the admin app root origin. Host each role app on its
own origin/root; path-based deployment on a single origin is not configured
and needs Vite base, router basename and PWA scope work first.

### Role/audience API verification

Run the backend and test at least the following with real or seeded staff
accounts:

1. A teacher-only account can log in to the teacher app, but not the admin
   app or admin API.
2. An admin-only account can log in to the admin app, but not the teacher
   app or teacher API.
3. A dual-role account can create separate teacher and admin sessions. Each
   session works only with its matching audience; neither token is accepted
   by the other role's protected routes.
4. Changing `can_teach`, `is_admin` or `active` takes effect for existing
   sessions on the next protected API request.
5. Pending-2FA and must-change-password tokens cannot be used as normal
   sessions, cannot cross audiences, and only work in their intended flow.
6. The one-time superadmin handoff opens the admin app, creates a normal
   school-scoped admin session, expires after two minutes, and rejects reuse
   of the same code. Confirm the admin JWT is stored only by the admin app.
   Confirm the code is in the URL fragment (not the page request URL) and is
   removed from browser history before the exchange request.
7. The legacy `/api/teacher/*` staff login alias still works for one release;
   for dual-role accounts it chooses teacher by design. New clients must use
   `/api/teacher/auth/*` and `/api/admin/auth/*`.
8. Put two different parent/staff accounts (including same-role users from
   different schools) through the same browser profile. After sign-out and
   sign-in, each must see only its own cached records. Confirm offline writes
   queued by one account remain queued for that account and do not sync using
   another account's session.

### Visual and mobile review

The automated Playwright checks cover login screens only. Manually inspect all
existing routes in each role app, at light and dark theme, desktop and phone
widths. Confirm brand colours meet the contrast requirement, headings/forms
remain legible, no role sees another app's navigation, and no route is
missing after moving it into its app-specific bundle. Capture screenshots for
all screens and themes as the Phase 1 visual-review evidence.

On phones, verify safe-area insets, `100dvh` layout, bottom tabs no more than
four visible items, the admin More sheet, 44px touch targets and 16px form
inputs. Confirm bottom navigation is absent on desktop. PDFs/receipts must
remain light regardless of the user's selected app theme.

### CI and release evidence

Push a branch and confirm the GitHub Actions workflow passes both jobs:
backend Ruff/pytest, plus frontend lint/unit tests/four app builds/Playwright.
Download and visually review the `edulink-browser-smoke-results` artifact.
CI workflow source is present, but a remote CI run is not available from this
execution environment.

The project did not receive a root `package-lock.json` in this handoff because
npm registry/cache access was unavailable here. `npm install` in a networked
environment must generate it, and it should be committed before a production
release to make transitive dependency resolution reproducible.

## Phase 2 — implementation present; owner verification pending

The owner explicitly authorized advancement while Phase 0/1 verification remains pending. This is a documented exception to the normal gate, not evidence that earlier phases passed. Phase 2 source and workflow setup is now present. **No APK was built or installed in this environment.** The Parent app is the only Capacitor shell enabled; the other three apps remain web/PWA apps for now.

### Environment setup and fail-closed CI

From the repository root:

```bash
# Create the reproducible workspace lockfile in a network-enabled environment.
npm install

# Backend and source tests, full workspace checks and browser tests.
python -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
npm run test:ui
npm run test:phase2
python -m pytest -q backend/tests scripts/tests
ruff check backend
node --test scripts/tests/*.test.mjs
npm run lint:apps
npm run build
npx playwright install --with-deps chromium
npm run test:e2e

# The shared release gate runs the complete release suite and stops on any failure.
node scripts/pre-apk-release.mjs
```

Commit the generated root `package-lock.json` before production releases. Push the repository and verify `.github/workflows/ci.yml`, `android-build.yml` and `web-bundle-release.yml` on a real GitHub runner.

### Required backend configuration

Configure the production API with `DOMAIN_TENANCY_ENFORCED=true`, the real `OWNER_DOMAIN` and `EDGE_DOMAIN`, exact trusted proxy IP addresses, private S3 credentials, a 32-byte `KEY_ENCRYPTION_MASTER_KEY`, `MOBILE_BUILD_TOKEN`, `RELEASE_PUBLISH_KEY`, and GitHub repository/token/branch settings. Set the matching GitHub repository secrets listed in `docs/ANDROID_RELEASE.md`. Add the production Superadmin app origin to `ALLOWED_ORIGINS`.

Run the full migration chain through `0007_subscription_expiry_notices` against fresh disposable SQLite and Postgres databases before deploying:

```bash
ENVIRONMENT=production SECRET_KEY=replace-with-a-random-secret \
  DATABASE_URL=sqlite:////tmp/edulink_phase2_migration.db \
  python -m alembic -c backend/alembic.ini upgrade head
```

### Phase 2 acceptance checklist

| # | Test | Expected result | Status |
|---|---|---|---|
| 1 | Parent domain routing | Verified school API host maps to that school; unknown or unverified API host is denied. Body `school_id` cannot switch tenant. | NOT RUN — owner environment |
| 2 | Custom domain setup | TXT proof and all four CNAMEs resolve to the expected edge targets; edge TLS is active for all four hostnames. | NOT RUN — DNS/edge provider required |
| 3 | Fallback domains | `api`, `parent`, `teacher` and `admin` hosts under `<school-slug>.<OWNER_DOMAIN>` resolve without custom DNS rows. | NOT RUN — deployed DNS required |
| 4 | Per-school keys | Enroll two test schools; confirm each has a different certificate fingerprint and its JKS/password material is encrypted in private storage. | NOT RUN — production key vault required |
| 5 | Encrypted backup/restore | Export School A's encrypted backup, restore it, verify its certificate fingerprint is unchanged, then build an APK using the restored key. | NOT RUN — object storage/keytool required |
| 6 | School build request | Admin A can request only School A's Parent APK; Admin A cannot see/request School B's build. Superadmin sees all builds. | NOT RUN — live API/GitHub required |
| 7 | APK artifact | Workflow builds debug and release APK, `apksigner` succeeds, checksum/size/fingerprint match backend record and Admin download/QR URL works. | NOT RUN — Android SDK/JDK/GitHub/S3 required |
| 8 | Secure token storage | On a physical Android device, login persists token in native secure storage; logout removes it; token is not left in localStorage. | NOT RUN — Android device required |
| 9 | Native configuration | APK school name, school ID, app ID and HTTPS API endpoint remain fixed after OTA web-bundle update. Native APK contains no service worker. | NOT RUN — Android device/build required |
| 10 | OTA success | Publish N; device checks within 30 minutes/on resume, verifies SHA-256, applies only after backgrounding for 5 minutes, then confirms a visible route and successful authenticated API call. | NOT RUN — device/storage required |
| 11 | OTA rollback | On a dedicated test device, publish one crashing and one blank-screen bundle; each fails to confirm, rolls back to the last good bundle on next launch and is not retried. | NOT RUN — dedicated device required |
| 12 | Same-school APK upgrade | Install School A APK N then install N+1 signed by the same school key; Android updates the existing app and retains data/session as designed. | NOT RUN — Android device required |
| 13 | Different-school APK | School B has a different app ID and signing key; its APK must not replace School A's installation. Verify it appears as a separate app if installed, not an in-place update. | NOT RUN — two test schools/devices required |
| 14 | Forced upgrade | Raise `MINIMUM_CLIENT_BUILD` only after compatible per-school APKs exist; old APK receives 426 and installs a checksum-verified same-school APK. | NOT RUN — production-like API/device required |
| 15 | Teacher offline write/sync | Teacher offline mark entry and account-safe sync must be verified in the Teacher app before a Teacher Capacitor shell is enabled. | NOT RUN — Teacher native shell deferred |

Do not mark Phase 2 passed until all applicable device, cross-tenant, backup/restore and release checks have evidence. Keep DNS/TLS, device behavior, key restore, two-school certificate comparison and update/rollback marked NOT RUN until actually performed.

## Completed school modules — owner acceptance remains required

The source implementations for M15 and M01–M14 are included in this handoff.
The tests and screens have not all been run against a live dependency-enabled
backend or a production-like database. Use the corresponding `specs/M*.md`
file as the detailed acceptance contract, then verify at least these grouped
flows:

| Area | Owner acceptance | Required evidence |
|---|---|---|
| Grading and marks (M15/M01/M02) | Apply a grading profile, test the profile resolver, mirror a key as hidden/view/edit, verify assignment-scoped component marks, save draft, submit, stale-version 409 and import preview. | Pytest `grading`/`marks` groups; teacher/admin/superadmin screenshots in both themes. |
| Students, teachers and UNEB (M03/M04/M05) | Edit/promote/status-change a student, change teacher assignments, candidate setup and readiness, verify template matching with a real official file. | CRUD/tenant/permissions tests; official UNEB template validation before enabling export. |
| Fees and reports (M08/M11/M14) | Record idempotent payment, verify UGX balance/receipt ownership, release results, change class, then retrieve the frozen historical report. | Payment retry/parent ownership tests; PDF output inspection. |
| Timetable and attendance (M06/M07) | Validate cover authorization and period ownership; test all attendance modes, corrections, lock rules, offline queue, conflict/reconciliation and class freeze rules. | Backend attendance/timetable tests plus two-role browser/device evidence. |
| Discipline and communications (M09/M10) | Teacher records incident, admin reviews it, parent only sees reviewed incident; send a notice to multi-child family and inspect deduplication, inbox and delivery retries. | Role-scoped API tests; real EgoSMS delivery evidence. Push remains disabled. |
| Staff access and audit (M12) | Confirm off/view/edit on every page, UI hides unauthorized links, API returns 403 for blocked actions, owner cannot be reduced/removed, audit entries are append-only. | Staff access matrix tests and audit row evidence. |
| Subscription and dashboard (M13/M14) | Verify owner-only plan/support pages, plan entitlements, invoice/payment scheduling, module feature enforcement, 14-day/3-day reminders and role-safe dashboard counters. | Migration and worker run evidence, SMS provider receipt, owner/staff dashboard screenshots. |

The subscription reminder worker must be scheduled daily (example `08:00`
Africa/Kampala); the communications delivery worker must run every minute.
See `README.md` for cron examples. Set `EDULINK_TIMEZONE` for deployments
outside the default `Africa/Kampala`.

### Current source checks recorded by the execution pass

- `npm run test:ui`: 20/20 passed, including PWA and Parent Android artwork/generator asset checks.
- `npm run test:phase2`: 8/8 passed.
- `python -m compileall -q backend`: passed.
- The marks import parser has five Node tests; generated icon assets are
  validated by config tests; Phase 2 native-delivery helper tests have seven Node tests.
- Backend pytest collection is blocked in the current environment by missing
  `sqlmodel`; frontend builds are blocked by absent workspace dependencies
  (`vite: not found`). These are NOT RUN/blocked, not passing checks.
- The full Alembic CLI chain, Postgres migration, Playwright, external SMS,
  official UNEB export, PDF storage, native APK signing and physical device
  flows remain owner verification items.

## Next scope after owner acceptance

The M01–M15 school modules are now implemented in source; see
`OWNER_VERIFY_FINAL.md` for their grouped acceptance tests. They still need
backend/API, migration, browser and real-provider verification. The remaining
three native role shells (Teacher, Admin, Superadmin) are still gated until
Parent Android acceptance and the Teacher offline marks flow have passed.
