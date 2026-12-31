# EduLink completion report — 21 December 2026

> **Update 2026-12-21 (verification pass).** Backend dependencies were installed and
> the backend gates executed: pytest 89/89 pass, Alembic 0001→0007 upgrade and
> downgrade/upgrade pass on SQLite, two migration bugs fixed. Ruff fails (504
> findings), npm is blocked (`cdn.sheetjs.com` unreachable), and Postgres, smoke,
> browser, Android and module acceptance are still not run. See
> `TEST_PHASE_REPORT.md`. Where older text below says pytest or Alembic is
> blocked or not run, this note supersedes it; older P0 "PARTIAL" cards keep
> their status until the remaining gates pass.


## Executive summary

The remaining school-management module source work has been carried through
in the order described by the original master runbook. The handoff now contains
four independent web/PWA apps, the Parent Capacitor delivery shell, the backend
workflows and model/migration support for grading, staff access, students,
teachers, UNEB readiness, fees, timetable, attendance, discipline,
communications, analytics, subscription and parent-history/dashboard gaps.

This is a **source implementation handoff**, not a production release sign-off.
The owner explicitly authorized the previous phases to proceed while they run
their tests. Phase 0, Phase 1, Phase 2 and the module acceptance gates remain
pending owner verification.

## Work completed in this pass

### M15, M01 and M02 — grading and marks

- Shared grading profiles, registry validation, scope resolution, presets,
  mirrors, version history and selective admin visibility remain the single
  source of truth for profile-driven grading.
- Teacher marks entry uses active profile components and assignment-scoped
  classes/subjects. It validates blank versus zero, score ranges, version
  conflicts and submission completeness.
- Paste and SheetJS workbook import support student-name/index matching,
  preview status and explicit apply/save; imported marks are not silently
  persisted.
- Admin settings render the mirrored keys and preserve owner-controlled
  profile permissions. The result release path freezes computed result state.

### M03, M04 and M05 — school records and UNEB

- Student edit/status/promotion/subject workflows and teacher account,
  assignment and removal workflows are present in the Admin app/API.
- UNEB candidate setup and teacher component scoring are limited to assigned
  candidate classes/subjects. Scores reject negative and non-finite values.
- Header fingerprinting and confidence-based mapping work with unknown and
  previously confirmed templates. The known-template mapping display bug was
  corrected in this pass.
- **UNEB export stays disabled** until the owner supplies the real, current
  official UNEB workbook and approves its output layout. Similar-looking
  headers or a remembered map are not an official template.

### M12 — staff access and audit

- Page-level `off` / `view` / `edit` access is enforced on protected API routes.
- The Admin sidebar now hides destinations not granted to the current staff
  member or not included in the school's plan. The access-map endpoint is
  available to authenticated Admin-role staff even when their dashboard page
  itself is disabled; it exposes only that staff member's own access map.
- Owner protections and audit write paths are in place. API authorization,
  audit immutability and owner invariants require the owner runtime test matrix.

### M08, M06 and M07 — fees, timetable and attendance

- Fee items, optional fee opt-ins, adjustments, brought-forward amounts,
  ledger calculations, payment idempotency, receipts and parent fee views use
  whole UGX values.
- Timetable, cover authorization and attendance workflows are wired into the
  teacher/admin apps. Attendance mode, correction requests, lock rules and
  offline/conflict handling need a running API and device/browser confirmation.
- Parent receipt PDF rendering and private object storage need production
  dependencies and storage credentials to be validated.

### M09, M10 and M11 — discipline, communications and analytics

- Teacher discipline entries remain restricted to assigned classes; parent
  visibility is withheld until admin review.
- Notices resolve audiences by school/class/phone and de-duplicate parents
  who have multiple enrolled children. Communications delivery claims can be
  recovered after a worker crash. SMS is not called delivered without a
  provider-confirmed send; push remains disabled.
- Analytics use released/approved results and active grading profiles;
  report jobs and frozen release snapshots support historical reports.
  Performance, PDF rendering and large-school execution need runtime checks.

### M13 and M14 — subscriptions, dashboards and parent history

- Plan entitlements, module feature overrides, invoices, payments, scheduled
  payments and owner support/billing views are present.
- Subscription management is owner-only in both API and Admin navigation.
  The Superadmin schools list displays plan and subscription state.
- Owner expiry reminders have a persistent unique claim table, stale-claim
  recovery, retry behavior and a 3-day-warning priority rule. Migration
  `0007_subscription_expiry_notices` creates the new delivery record.
- Admin dashboard counts are hidden when the staff member lacks the relevant
  page permission or the school's plan does not include the module. Parent
  history reads frozen result snapshots, including after class changes.

### Cross-cutting hardening

- Added `EDULINK_TIMEZONE` with default `Africa/Kampala` and applied the
  configured school calendar to date-sensitive school workflows and expiry
  checks. Audit/event timestamps remain UTC.
- Documented daily subscription reminders and every-minute communications
  worker schedules.
- Updated README, module feature board, execution state, blockers, owner
  checklist and master handoff status to remove stale claims that fees/imports
  or deferred modules were not implemented.


### Final source-completion additions

- Replaced the four identical placeholder PWA icon drawings with a consistent
  EduLink open-book/connection mark. Each role app now has real 192px and 512px
  PNG icons, a scalable SVG icon, and a 180px Apple touch icon.
- Updated the shared PWA manifest to declare installable PNG sizes and a
  maskable 512px asset; each app HTML now links the SVG, raster and Apple touch
  icons.
- Added Parent Android source artwork (`icon.png` 1024x1024 and `splash.png`
  2732x2732) for Capacitor asset generation, plus instructions in
  `apps/parent/resources/README.md` and `docs/ANDROID_RELEASE.md`.
- Pinned `@capacitor/assets` 4.0.0 in the Parent workspace and added the
  `assets:parent:android` root script for repeatable Android resource generation.
- Added automated asset tests for all four PWAs, manifest declarations, Parent
  Android source dimensions, and the pinned generator/script. Owner visual/brand
  approval remains pending.

## Source validation performed here

| Check | Result | Scope |
|---|---:|---|
| `npm run test:ui` | PASS — 20/20 | Node-only shared UI/API/config/sync/marks-import unit tests. |
| `npm run test:phase2` | PASS — 8/8 | Android/native helper and delivery source tests. |
| `python -m pytest -q scripts/tests` | PASS — 2/2 | Native configuration tests only. |
| `python -m compileall -q backend scripts` | PASS | Python syntax compilation only. |
| TypeScript `transpileModule` JSX/TSX syntax scan | PASS — 68 files | Syntax only; no dependency resolution or type checking. |
| `node --check` JavaScript scan | PASS — 37 files | Latest scoped scan; parse check only. |
| Relative app/package import scan | PASS — 137 imports, zero missing | Static local-path scan only. |
| Workspace package JSON parse | PASS | Root and each app/package manifest parse. |
| GitHub Actions YAML parse | PASS — 3 workflows | `ci.yml`, `android-build.yml`, `web-bundle-release.yml`. |

## Checks not completed — exact reasons

| Check | Status | Reason |
|---|---|---|
| `python -m pytest -q backend/tests scripts/tests` | PASS — 89/89 (2026-12-21) | Was BLOCKED on `sqlmodel`; see `TEST_PHASE_REPORT.md`. |
| `npm run lint:apps` | BLOCKED | ESLint is absent (`eslint: not found`); workspace dependencies are not installed. |
| `npm run build` | BLOCKED | Vite is absent (`vite: not found`); npm registry/cache access had prevented installing dependencies. |
| Alembic `upgrade head` through revision 0007 | PASS on SQLite (2026-12-21) | Downgrade/re-upgrade also pass after two migration fixes. Postgres NOT RUN. |
| `tools/smoke_e2e.py` / backend HTTP tests | NOT RUN | Backend cannot start without its dependencies. |
| Playwright + human screen review | NOT RUN | Playwright/Chromium and a running API are unavailable. |
| SMS, push, PDF/private storage | NOT RUN | EgoSMS/FCM credentials, provider credit and production storage are not connected. |
| Official UNEB workbook export | BLOCKED BY INPUT | Actual official workbook/template has not been supplied or validated. |
| Android Gradle build, signing, install, OTA and rollback | NOT RUN | Android SDK/apksigner, GitHub runner secrets, object storage and devices are unavailable. |
| Final PWA icon artwork | PARTIAL | Placeholder artwork replaced with generated EduLink artwork and 192/512 PNG/SVG/Apple touch assets; owner brand approval and generated Android mipmap review remain. |

## Test coverage note

The backend source suite contains 68 pytest test functions (89 collected cases including scripts), but that is not a
complete automated acceptance suite for every M01–M15 rule. Existing tests
cover parent ownership, tenant boundaries, role/audience authentication, core
workflows, grading/template helpers, signing-key envelopes, and selected
dashboard/subscription helper behavior. Dedicated endpoint-level regression
coverage still needs to be expanded for the full fee ledger/receipts, timetable
and cover collisions, attendance modes/corrections/offline replay, discipline
review visibility, communication recipient deduplication/dispatch recovery,
analytics/report snapshots, subscription entitlement enforcement/payments,
and the complete staff page-access/audit matrix. The detailed matrix in
`OWNER_VERIFY_FINAL.md` is an acceptance plan, not proof these tests already
exist or have passed.

## Explicit remaining owner work

1. Install backend requirements; expand the module-specific pytest coverage
   identified above; then run the full backend suite, full migration chain on
   disposable SQLite and target Postgres, smoke checks and the release script.
2. Run `npm install` in a network-enabled environment, commit the generated
   root `package-lock.json`, then run lint, all four Vite builds and Playwright.
3. Complete the module acceptance groups in `OWNER_VERIFY_FINAL.md`, in both
   light and dark modes and at desktop/mobile sizes.
4. Configure EgoSMS, private storage, production DNS/TLS, trusted proxies,
   release GitHub secrets and the daily/continuous worker schedules.
5. Supply and approve the actual UNEB workbook before enabling export; keep
   push disabled until the FCM integration is configured and device-tested.
6. Build and sign the Parent APK, perform key backup/restore and real-device
   OTA/rollback tests. Build the other three native shells only after Parent
   acceptance and Teacher offline marks acceptance.
7. Review and approve the generated EduLink brand artwork, then generate and review Parent Android mipmap/splash resources using the documented Capacitor assets workflow.

Nothing in the blocked/not-run list has been counted as passed.
