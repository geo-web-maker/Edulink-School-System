# EduLink Phase 1 Execution Report

**Date:** 2026-12-20  
**Scope:** Phase 1 — four role-specific web apps and shared workspace  
**Overall status:** Source implementation completed to the extent possible;
verification is **pending owner testing**.  
**Phase 0 status:** Still open. The owner explicitly asked for Phase 1 to
proceed and said they would run the tests. This report records that exception;
it does not mark Phase 0 as passed.  
**Phase 2:** Not started.

## 1. Delivered in source

### Four role apps and workspace

Created `apps/parent`, `apps/teacher`, `apps/admin` and `apps/superadmin` as
separate Vite entry points with role-specific route imports and manifests.
Created shared packages for API client, authentication, configuration,
IndexedDB sync/status and UI/theme/shells. Each role has a distinct local
storage token/user key. Offline IndexedDB databases are isolated by app
role, school and signed-in identity; queued writes remain attached to the same
account across sign-out. A queue drain captures the originating session token,
pins requests to it, and stops when that session changes so the remaining
rows cannot be submitted with another account’s token. Each app is configured to build independently and
has a separate development port (5173–5176).

The original `frontend/` single-app tree is retained as a legacy reference;
it was not removed or reset.

### API audience and staff permissions

Added `aud` to signed JWTs and enforced role/audience matching in backend role
guards. Added independent `Teacher.can_teach` and `Teacher.is_admin` flags so
a dual-role staff member may sign in to the two apps separately. Added
role-specific staff authentication endpoints under `/api/teacher/auth/*` and
`/api/admin/auth/*`; the old shared `/api/teacher/*` endpoints remain as a
one-release compatibility alias.

Added Alembic revision `0002_staff_role_flags` to copy existing role values
to the new permission flags. The downgrade maps a dual-role account to admin
because the former schema could store only one role; review before downgrade.

### Cross-origin superadmin handoff

Replaced the prior cross-origin JWT storage idea with a random, short-lived,
single-use handoff code. The database stores only a SHA-256 digest. The
admin app exchanges the code for its own admin-audience token. The code is
passed in a URL fragment (not sent in the initial admin page request) and is
removed from browser history before exchange. Added
revision `0003_impersonation_grants` and backend regression coverage for the
single-use exchange.

### Theme, branding and mobile shells

Added system/light/dark themes, per-role/per-account preference storage,
readable brand foreground calculation, explicit light PDF surfaces, shared
app shells, safe-area-aware mobile bottom tabs, a More sheet for overflow,
100dvh layouts, 44px touch targets and 16px form controls. Generic API
responses are not put in the service-worker cache; offline IndexedDB data
is scoped by role, school and signed-in account.

### CI and tests

Added a GitHub Actions workflow for backend Ruff/pytest and frontend lint,
shared-package tests, all four app builds, Playwright login/theme screenshots
and artifact upload. Added browser smoke coverage for each role's login
screen in light/dark theme and desktop/mobile viewport sizes.

Added Node unit tests for:

- WCAG AA text contrast, invalid colour fallback and light/dark palettes.
- Isolation of parent and admin token/user storage.
- Unique token/user storage keys for all four role apps.
- Superadmin admin-app destination configuration.
- Offline cache database isolation by role, school and signed-in account.
- Sync queue token pinning and account-switch interruption; old-account writes
  remain queued in the old account database.
- Queue creation is rejected without an authenticated session.

## 2. Verification actually completed here

| Check | Result | Evidence / limitation |
|---|---|---|
| Python syntax compile (`python -m compileall -q backend`) | PASS | Backend, migrations and tests compile. |
| Node syntax check for `.js` files | PASS | 33 files; JSX syntax is not included in Node's `--check`. |
| Workspace `package.json` parse | PASS | Root and workspace manifests parse as JSON. |
| Relative import scan in apps/packages | PASS | No unresolved relative JS/JSX module paths found. |
| Node shared-package unit tests | PASS | 10/10 passed on Node v22.16.0, including role/school/account-scoped IndexedDB naming and account-switch-safe sync queue behavior. |
| Direct Phase 0 initial SQLite migration operations | PASS (prior execution) | Original 18-table initial migration upgrade/downgrade was exercised directly; does not validate the full current Alembic chain. |
| Direct 0002/0003 Alembic Operations simulation | PASS (isolated schema) | Staff-role data mapping, impersonation grant table/indexes and both downgrades were exercised on a minimal SQLite schema; this is not a full app database run. |
| Backend pure branding helper checks | PASS | Colour normalization and WCAG AA contrast passed on the difficult-colour set. |
| Full backend Pytest | NOT RUN | SQLModel is unavailable: `ModuleNotFoundError: No module named 'sqlmodel'`. |
| Alembic CLI upgrade through all revisions | NOT RUN | Backend metadata load is blocked by missing SQLModel. |
| Ruff | NOT RUN | Ruff is not installed. |
| npm install / root lockfile | BLOCKED | Offline lockfile creation returned `ENOTCACHED`; networked lockfile command timed out. No root `package-lock.json` was generated. |
| ESLint | NOT RUN | npm dependencies are not installed. |
| Four production Vite/PWA builds | NOT RUN | Vite/VitePWA dependencies are not installed. |
| Playwright login/theme suite | NOT RUN | Playwright package and Chromium are not installed. |
| Remote GitHub Actions run | NOT RUN | Requires push/remote runner. |
| Full manual visual review | PENDING OWNER | Every screen/theme/device needs review; automated tests only cover login screens. |
| Postgres, real SMS and production CORS | PENDING OWNER | Requires target environment/provider credentials. |

The `npm install` workflow currently resolves pinned direct dependencies in
CI. Because the root lockfile could not be generated here, transitive package
versions are not locked in this archive. The owner should run `npm install`
with registry access, commit the resulting `package-lock.json`, and then
consider re-enabling npm caching in CI.

## 3. Owner checks required before release

See `OWNER_VERIFY.md` for copyable commands and acceptance criteria. In
particular, the owner must:

1. Complete Phase 0 SQLite/Postgres migrations, pytest, and smoke tests.
2. Install npm dependencies, generate/commit the lockfile, and pass lint,
   ten shared-package unit tests, four independent builds and Playwright.
3. Validate teacher-only, admin-only and dual-role users against both API
   audiences, including revocation and pending-token restrictions.
4. Test the superadmin-to-admin handoff across the actual deployed app
   origins, confirm CORS, expiry and replay rejection.
5. Review every screen at light/dark theme and desktop/phone widths, and
   retain screenshots as Phase 1 exit evidence.
6. Verify real SMS and production Postgres separately.

## 4. Phase 2 status

Phase 2 (Capacitor/Android APKs, school-specific signing, keystore vault,
background live updates, rollback and minimum-version gating) is intentionally
not started. It remains the next phase after Phase 1 is verified.

## 5. Remaining known gaps

- Phase 0 has not passed the full runtime gate in this environment.
- Root `package-lock.json` is not present.
- App build outputs, real route navigation, backend auth/audience flows,
  Alembic execution and Playwright screenshots remain unverified.
- Human review of all routes and themes remains outstanding.
- PWA icon SVGs are placeholders and need final EduLink artwork.
- Offline behavior requires validation on real devices; authenticated API
  response caching is intentionally disabled.
- Host each role PWA at its own origin/root. Path-based deployment on one
  shared origin requires additional Vite base, router basename and PWA scope
  configuration not included in this source phase.
- Cross-origin admin destination and CORS must match the eventual deployment.
- Phase 2 Android/live-update work has not started.
